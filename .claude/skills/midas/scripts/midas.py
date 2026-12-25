#!/usr/bin/env python3
# /// script
# requires-python = ">=3.10"
# dependencies = ["anthropic>=2.19"]
# ///
"""Talk to Midas, the managed sales agent.

  midas.py start "client brief"            start a campaign (--budget 10 caps Claude usage, in USD)
  midas.py send SESSION "message"          answer Midas or add an instruction
  midas.py watch SESSION                   pick up a session again and wait for it
  midas.py approve SESSION CREDITS         approve the pending request, up to CREDITS (--phones N)
  midas.py decline SESSION ["reason"]      decline the pending request
  midas.py decide SESSION EVENT allow|deny answer any other call that needs a person
  midas.py budget SESSION USD              change the Claude usage cap

Every command except budget then follows the session until Midas needs something, and ends with a STATUS
line. Spreadsheets are saved to ./midas-output/<session>/.

The credit limit is enforced here: calls that spend Apollo credits wait for this script, and it lets one
through only while the total stays within what was approved. Approvals live in the session's own history,
so any computer can pick the session up.
"""
import argparse
import json
import os
import re
import sys
import time
from pathlib import Path

POLL_SECONDS = 4
APPROVAL_TOOL = "request_credit_approval"
SAVE_TOOLS = {"apollo_contacts_bulk_create", "apollo_labels_add_entity_ids_to_label_names"}
BLOCKED_OPTIONS = ("run_waterfall_email", "run_waterfall_phone", "reveal_personal_emails")
BATCH_LIMIT = 10  # most companies or people Apollo takes in one enrichment call
EVENT_TYPES = [
    "user.message", "user.tool_confirmation", "user.custom_tool_result",
    "agent.message", "agent.tool_use", "agent.mcp_tool_use", "agent.custom_tool_use",
    "session.error", "session.status_running", "session.status_idle", "session.status_terminated",
]
CALL_TYPES = ("agent.tool_use", "agent.mcp_tool_use", "agent.custom_tool_use")


# --- Approval rules -------------------------------------------------------------------------------


def call_cost(name, args):
    """Most (credits, phone reveals) a call can use, or None if it spends nothing."""
    if name == "apollo_mixed_companies_search":
        return 1, 0
    if name == "apollo_organizations_bulk_enrich":
        return len(args.get("domains") or range(BATCH_LIMIT)), 0
    if name == "apollo_people_bulk_match":
        people = len(args.get("details") or range(BATCH_LIMIT))
        return people, people if args.get("reveal_phone_number") else 0
    return None


class Ledger:
    """What was asked, approved and spent, rebuilt from the session's events."""

    def __init__(self, events, sent=None, answered=()):
        # sent, answered: what this process just decided, which may not be in the history yet
        self.calls = {e.id: e for e in events if e.type in CALL_TYPES}
        self.decisions = dict(sent or {})
        self.closed = set(answered)
        self.approved = False
        self.credit_limit = self.phone_limit = 0
        for e in events:
            if e.type == "user.tool_confirmation":
                self.decisions[e.tool_use_id] = e.result
            elif e.type == "user.custom_tool_result":
                self.closed.add(e.custom_tool_use_id)
                self._add_approval(e)
        self.credits = self.phones = 0
        for call_id, result in self.decisions.items():
            call = self.calls.get(call_id)
            cost = call_cost(call.name, call.input) if call and result == "allow" else None
            if cost:
                self.credits += cost[0]
                self.phones += cost[1]

    def _add_approval(self, event):
        call = self.calls.get(event.custom_tool_use_id)
        if not call or call.name != APPROVAL_TOOL or event.is_error:
            return
        try:
            answer = json.loads(event.content[0].text)
        except (AttributeError, IndexError, TypeError, ValueError):
            return
        if isinstance(answer, dict) and answer.get("approved") is True:
            self.approved = True
            self.credit_limit += answer["credits"]
            self.phone_limit += answer["phone_reveals"]

    def pending_approval(self):
        for call in self.calls.values():
            if (call.type == "agent.custom_tool_use" and call.name == APPROVAL_TOOL
                    and call.evaluated_permission != "deny" and call.id not in self.closed):
                return call
        return None

    def waiting_calls(self):
        return [c for c in self.calls.values()
                if c.evaluated_permission == "ask" and c.id not in self.decisions]

    def judge(self, call):
        """(result, reason) for a waiting call; result None means a person has to decide."""
        if call.type != "agent.mcp_tool_use":
            return None, ""
        cost = call_cost(call.name, call.input)
        if cost is None and call.name not in SAVE_TOOLS:
            return None, ""
        if not self.approved:
            return "deny", f"No approval yet. Call {APPROVAL_TOOL} first."
        if cost is None:
            return "allow", ""
        used = [o for o in BLOCKED_OPTIONS if call.input.get(o)]
        if used:
            return "deny", f"Not allowed in this setup: {', '.join(used)}."
        if self.credits + cost[0] > self.credit_limit:
            return "deny", (f"Over the credit limit: {self.credits} of {self.credit_limit} used and this call can "
                            f"use {cost[0]}. Call {APPROVAL_TOOL} for the extra amount.")
        if self.phones + cost[1] > self.phone_limit:
            return "deny", (f"Over the phone reveal limit: {self.phones} of {self.phone_limit} used and this call "
                            f"can use {cost[1]}. Call {APPROVAL_TOOL} for the extra amount.")
        return "allow", ""


def turn_ended(events, message_id=None):
    """The event that ended the current turn, or None while Midas is still working or waiting on a call."""
    last = None
    for e in events:
        if e.type == "session.status_terminated":
            return e
        if e.type == "session.status_idle":
            last = e if e.stop_reason.type != "requires_action" else None
        elif e.type == "session.status_running":
            last = None
        elif e.type == "user.message" and (e.id == message_id or not e.processed_at):
            last = None
    if message_id and not any(e.id == message_id and e.processed_at for e in events):
        return None  # our message is still queued, so an earlier turn's end doesn't count
    return last


# --- Session client -------------------------------------------------------------------------------


def load_ids():
    """Agent, environment and vault IDs: from MIDAS_* variables, else the claude-lock.json `ant apply` wrote."""
    ids = {k: os.environ.get(f"MIDAS_{k.upper()}_ID") for k in ("agent", "environment", "vault")}
    if all(ids.values()):
        return ids
    here = Path(__file__).resolve()
    for folder in [*here.parents, Path.cwd(), *Path.cwd().parents]:
        lock = folder / "claude-lock.json"
        if lock.is_file():
            resources = json.loads(lock.read_text(encoding="utf-8")).get("resources", {})
            for key in ids:
                entry = resources.get(f"./agents/midas/{key}.{'md' if key == 'agent' else 'yaml'}", {})
                ids[key] = ids[key] or entry.get("id")
            break
    missing = [k for k, v in ids.items() if not v]
    if missing:
        sys.exit(f"Midas isn't set up yet (no ID for: {', '.join(missing)}). Follow agents/midas/README.md.")
    return ids


class Session:
    def __init__(self, client, session_id, out):
        from anthropic import BadRequestError
        self.refused = BadRequestError
        self.api = client.beta.sessions
        self.files_api = client.beta.files
        self.id = session_id
        self.out = Path(out) / session_id
        self.seen_path = Path.home() / ".midas" / f"{session_id}.json"
        self.seen = {"printed": [], "files": []}
        if self.seen_path.is_file():
            self.seen = json.loads(self.seen_path.read_text())
        self.sent = {}

    def save_seen(self):
        self.seen_path.parent.mkdir(parents=True, exist_ok=True)
        self.seen_path.write_text(json.dumps(self.seen))

    def events(self):
        return list(self.api.events.list(self.id, order="asc", types=EVENT_TYPES))

    def send(self, event):
        return self.api.events.send(self.id, events=[event])

    def message(self, text):
        reply = self.send({"type": "user.message", "content": [{"type": "text", "text": text}]})
        return reply.data[0].id

    def confirm(self, call_id, result, reason=""):
        event = {"type": "user.tool_confirmation", "tool_use_id": call_id, "result": result}
        if result == "deny" and reason:
            event["deny_message"] = reason
        self.sent[call_id] = result  # recorded first, so a failed send still counts against the limit
        try:
            self.send(event)
        except self.refused as error:
            self.sent[call_id] = "closed"  # the server already closed the call, or someone else answered it
            print(f"\nNo longer waiting for an answer: {call_id} ({error.message})", flush=True)

    def answer_approval(self, call_id, answer):
        self.send({"type": "user.custom_tool_result", "custom_tool_use_id": call_id,
                   "content": [{"type": "text", "text": json.dumps(answer)}]})

    def show(self, events):
        for e in events:
            if e.id in self.seen["printed"]:
                continue
            if e.type == "agent.message":
                print("\nMidas: " + "".join(b.text for b in e.content if b.type == "text"), flush=True)
            elif e.type == "session.error":
                print(f"\nSession error: {e.error.message}", flush=True)
            else:
                continue
            self.seen["printed"].append(e.id)
        self.save_seen()

    def download(self):
        for f in self.files_api.list(scope_id=self.id, betas=["managed-agents-2026-04-01"]):
            if not f.downloadable or f.id in self.seen["files"]:
                continue
            # The agent chose this name, so keep only a plain file name
            name = re.sub(r"[^\w .()&-]", "_", Path(f.filename.replace("\\", "/")).name).lstrip(".") or f.id
            path = self.out / name
            n = 2
            while path.exists():
                path = self.out / f"{Path(name).stem} ({n}){Path(name).suffix}"
                n += 1
            self.out.mkdir(parents=True, exist_ok=True)
            self.files_api.download(f.id).write_to_file(path)
            self.seen["files"].append(f.id)
            self.save_seen()
            print(f"\nSaved file: {path.resolve()}", flush=True)

    def follow(self, message_id=None, answered=()):
        """Answer the calls the rules cover, and return a status once a person is needed or the turn is over."""
        while True:
            events = self.events()
            self.show(events)
            ledger = Ledger(events, self.sent, answered)

            for call in ledger.waiting_calls():
                result, reason = ledger.judge(call)
                if result is None:
                    print(f"\nMidas wants to run {call.name}: {json.dumps(call.input)[:1500]}\nEvent: {call.id}")
                    return "needs_decision"
                self.confirm(call.id, result, reason)
                ledger = Ledger(events, self.sent, answered)  # the next call must see this one's cost

            request = ledger.pending_approval()
            if request:
                self.print_request(request.input, ledger)
                return "needs_credit_approval"

            end = turn_ended(events, message_id)
            if end:
                if ledger.credits:
                    time.sleep(3)  # new files take a moment to be listed
                self.download()
                if ledger.approved:
                    print(f"\nCredits allowed so far: {ledger.credits} of {ledger.credit_limit} approved "
                          "(counted at each call's maximum, so the real spend can be lower)")
                if end.type == "session.status_terminated":
                    return "terminated"
                return {"end_turn": "waiting_for_reply"}.get(end.stop_reason.type, end.stop_reason.type)
            time.sleep(POLL_SECONDS)

    @staticmethod
    def print_request(ask, ledger):
        print("\nCREDIT APPROVAL NEEDED")
        print(ask.get("summary", ""))
        print(f"Apollo credits requested: up to {ask.get('max_credits')}")
        phones = ask.get("max_phone_reveals") or 0
        if phones:
            print(f"Phone numbers requested: up to {phones}. Each number found costs extra credits on top.")
        print(f"Credits left in Apollo: {ask.get('credits_remaining')}")
        if ledger.approved:
            print(f"Already approved: {ledger.credit_limit} credits, {ledger.credits} used")


# --- Commands -------------------------------------------------------------------------------------


def usd_budget(dollars):
    return {"type": "limit", "max_list_cost": {"amount": str(round(dollars * 100)), "currency": "USD"}}


def positive(kind, minimum):
    def parse(text):
        value = kind(text)
        if not value >= minimum or value == float("inf"):
            raise argparse.ArgumentTypeError(f"must be at least {minimum}")
        return value
    return parse


def parse_args(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--out", default="midas-output", help="folder for the spreadsheets")
    commands = parser.add_subparsers(dest="command", required=True)
    p = commands.add_parser("start")
    p.add_argument("text")
    p.add_argument("--budget", type=positive(float, 0.01), default=10.0, help="cap on Claude usage in USD")
    for name in ("send", "watch", "approve", "decline", "decide", "budget"):
        p = commands.add_parser(name)
        p.add_argument("session")
        if name == "send":
            p.add_argument("text")
        elif name == "approve":
            p.add_argument("credits", type=positive(int, 1))
            p.add_argument("--phones", type=positive(int, 0), default=0, help="phone reveals approved")
        elif name == "decline":
            p.add_argument("reason", nargs="?", default="")
        elif name == "decide":
            p.add_argument("event")
            p.add_argument("result", choices=["allow", "deny"])
        elif name == "budget":
            p.add_argument("usd", type=positive(float, 0.01))
    return parser.parse_args(argv)


def main():
    for stream in (sys.stdout, sys.stderr):
        stream.reconfigure(encoding="utf-8")  # Windows consoles can't print every character otherwise
    args = parse_args()
    try:
        import anthropic
    except ImportError:
        sys.exit("The Claude SDK is missing. Run: pip install 'anthropic>=2.19'")
    client = anthropic.Anthropic(max_retries=6)

    try:
        run(client, args)
    except KeyboardInterrupt:
        sys.exit("\nStopped watching. Midas keeps its place; use `watch` to pick it up again.")
    except anthropic.AuthenticationError:
        sys.exit("Claude refused the sign-in. Run `ant auth login`, or set ANTHROPIC_API_KEY.")
    except anthropic.APIStatusError as error:
        sys.exit(f"Claude API error {error.status_code}: {error.message}")
    except anthropic.APIConnectionError as error:
        sys.exit(f"Can't reach the Claude API: {error}. Use `watch` to pick the session up again.")


def run(client, args):
    message_id = None
    answered = []
    if args.command == "start":
        ids = load_ids()
        created = client.beta.sessions.create(
            agent=ids["agent"], environment_id=ids["environment"], vault_ids=[ids["vault"]],
            title=args.text.strip().splitlines()[0][:80] if args.text.strip() else "Midas",
            async_tools={"type": "enabled"}, budget=usd_budget(args.budget),
        )
        args.session = created.id
        print(f"SESSION: {created.id}", flush=True)
    session = Session(client, args.session, args.out)

    if args.command in ("start", "send"):
        message_id = session.message(args.text)
    elif args.command in ("approve", "decline"):
        request = Ledger(session.events()).pending_approval()
        if not request:
            sys.exit("Nothing is waiting for a credit approval in this session.")
        if args.command == "approve":
            asked = request.input
            if args.credits > asked["max_credits"] or args.phones > asked["max_phone_reveals"]:
                sys.exit(f"Midas asked for {asked['max_credits']} credits and {asked['max_phone_reveals']} phone "
                         "reveals. Approve that much or less.")
            answer = {"approved": True, "credits": args.credits, "phone_reveals": args.phones}
        else:
            answer = {"approved": False, "reason": args.reason}
        session.answer_approval(request.id, answer)
        answered = [request.id]
    elif args.command == "decide":
        ledger = Ledger(session.events())
        call = next((c for c in ledger.waiting_calls() if c.id == args.event), None)
        if not call:
            sys.exit("That call isn't waiting for an answer.")
        if args.result == "allow" and ledger.judge(call)[0] is not None:
            sys.exit("Calls that spend credits or save to Apollo follow the approved limits. Use `watch` or `approve`.")
        session.confirm(args.event, args.result)
    elif args.command == "budget":
        client.beta.sessions.update(args.session, budget=usd_budget(args.usd))
        print(f"Claude usage cap is now ${args.usd:.2f}. A paused session resumes by itself; use `watch` to follow it.")
        return

    print(f"STATUS: {session.follow(message_id, answered)}\nSESSION: {args.session}")


if __name__ == "__main__":
    main()
