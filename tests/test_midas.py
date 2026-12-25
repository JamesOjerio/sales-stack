"""Tests for the rules that decide which of Midas' calls may run. Run with: pytest tests"""
import json
import sys
from pathlib import Path
from types import SimpleNamespace as NS

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / ".claude/skills/midas/scripts"))
import midas  # noqa: E402


def paid(id, people=10, **options):
    return NS(type="agent.mcp_tool_use", id=id, name="apollo_people_bulk_match", evaluated_permission="ask",
              input={"details": [{"id": str(i)} for i in range(people)], **options})


def mcp(id, name, **args):
    return NS(type="agent.mcp_tool_use", id=id, name=name, evaluated_permission="ask", input=args)


def ask(id="ask1", credits=20, phones=0):
    return NS(type="agent.custom_tool_use", id=id, name=midas.APPROVAL_TOOL, evaluated_permission="allow",
              input={"summary": "s", "max_credits": credits, "max_phone_reveals": phones, "credits_remaining": 99})


def answer(id="ask1", credits=20, phones=0, approved=True, is_error=False):
    text = json.dumps({"approved": approved, "credits": credits, "phone_reveals": phones})
    return NS(type="user.custom_tool_result", id="r" + id, custom_tool_use_id=id, is_error=is_error,
              content=[NS(type="text", text=text)])


def allow(id):
    return NS(type="user.tool_confirmation", id="c" + id, tool_use_id=id, result="allow")


def verdict(events, call, sent=None):
    return midas.Ledger([*events, call], sent).judge(call)[0]


@pytest.mark.parametrize("name", ["apollo_people_bulk_match", "apollo_mixed_companies_search",
                                  "apollo_organizations_bulk_enrich", *midas.SAVE_TOOLS])
def test_nothing_is_spent_or_saved_before_approval(name):
    call = mcp("a", name)
    assert verdict([], call) == "deny"
    assert verdict([ask()], call) == "deny"
    assert verdict([ask(), answer(approved=False)], call) == "deny"
    assert verdict([ask(), answer(is_error=True)], call) == "deny"
    assert verdict([ask(), answer()], call) == "allow"


def test_spending_stops_at_the_limit():
    start = [ask(), answer(credits=20), paid("a"), allow("a")]
    assert verdict(start, paid("b", 10)) == "allow"
    assert verdict(start, paid("b", 11)) == "deny"
    assert verdict([*start, paid("b"), allow("b")], mcp("c", "apollo_mixed_companies_search")) == "deny"


def test_calls_just_allowed_count_before_the_history_shows_them():
    events = [ask(), answer(credits=15), paid("a"), paid("b")]
    assert midas.Ledger(events, {"a": "allow"}).judge(events[-1])[0] == "deny"


def test_a_second_approval_adds_to_the_first():
    events = [ask(), answer(credits=10), paid("a"), allow("a"), ask("ask2"), answer("ask2", credits=10)]
    assert verdict(events, paid("b")) == "allow"


def test_phone_reveals_have_their_own_limit():
    assert verdict([ask(), answer()], paid("a", 5, reveal_phone_number=True)) == "deny"
    assert verdict([ask(), answer(phones=5)], paid("a", 5, reveal_phone_number=True)) == "allow"


@pytest.mark.parametrize("option", midas.BLOCKED_OPTIONS)
def test_variable_cost_options_are_blocked(option):
    assert verdict([ask(), answer()], paid("a", 1, **{option: True})) == "deny"


def test_missing_people_list_counts_as_a_full_batch():
    assert verdict([ask(), answer(credits=9)], mcp("a", "apollo_people_bulk_match")) == "deny"


def test_unknown_calls_go_to_a_person():
    shell = NS(type="agent.tool_use", id="a", name="bash", evaluated_permission="ask", input={"command": "ls"})
    assert verdict([ask(), answer()], shell) is None
    assert verdict([ask(), answer()], mcp("b", "apollo_something_new")) is None


def test_only_the_approval_tool_can_approve():
    other = ask()
    other.name = "something_else"
    assert verdict([other, answer()], paid("a")) == "deny"


def status(kind, reason=None):
    return NS(type=f"session.status_{kind}", id=kind, stop_reason=NS(type=reason))


def test_turn_ends_only_on_a_final_idle_after_our_message():
    sent = NS(type="user.message", id="m2", processed_at=None)
    done = NS(type="user.message", id="m2", processed_at="now")
    end = status("idle", "end_turn")
    assert midas.turn_ended([end]) is end
    assert midas.turn_ended([status("idle", "requires_action")]) is None
    assert midas.turn_ended([end, status("running")]) is None
    assert midas.turn_ended([end], "m2") is None
    assert midas.turn_ended([end, sent], "m2") is None
    assert midas.turn_ended([end, done], "m2") is None
    assert midas.turn_ended([end, done, status("running"), end], "m2") is end


def test_every_paid_or_saving_tool_waits_for_approval_in_the_agent_file():
    yaml = pytest.importorskip("yaml")
    config = yaml.safe_load((ROOT / "agents/midas/agent.md").read_text(encoding="utf-8").split("---\n")[1])
    apollo = next(t for t in config["tools"] if t["type"] == "mcp_toolset")
    assert apollo["default_config"]["enabled"] is False
    policy = {c["name"]: c["permission_policy"]["type"] for c in apollo["configs"]}
    gated = {n for n, p in policy.items() if p == "always_ask"}
    assert gated == {"apollo_mixed_companies_search", "apollo_organizations_bulk_enrich",
                     "apollo_people_bulk_match", *midas.SAVE_TOOLS}
