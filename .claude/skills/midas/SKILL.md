---
name: midas
description: Hand work to Midas, the managed sales agent that runs the sales-stack skills. Use whenever the user mentions Midas by name; mentions or describes a skill in the sales-stack repository, such as the Apollo Lead Gen Playbook; or asks for something those skills cover without naming them, such as finding leads, prospects, decision-makers or target companies, building a prospect or lead list for a client, or running a lead generation campaign in Apollo. Prefer this over running apollo-lead-gen-playbook directly, unless the user asks to run it here without Midas.
---

# Midas

Midas is a Claude managed agent. It runs on the Claude Platform with its own Apollo sign-in, and you talk to it through `scripts/midas.py` in this skill's folder. Your job is to carry messages between the user and Midas and to bring back the spreadsheet. Don't do Midas' work yourself or call Apollo tools alongside it.

## Run a campaign

1. **Start.** Pass on the user's brief in their own words, plus details they gave earlier in the chat. If they only said "Midas", ask what they need first.
   ```
   python scripts/midas.py start "Client: ... Industry: ... Country: ... Titles: ... Leads: ..."
   ```
   Keep the `SESSION` ID it prints. Each command waits until Midas needs something, which can take many minutes, so run it in the background. If it is cut off, run `watch SESSION`.
2. **Follow the `STATUS` line** it ends with:

| Status | What to do |
|---|---|
| `waiting_for_reply` | Show the user Midas' message. If it asks something, get their answer and run `send SESSION "..."`. If the campaign is finished, give them the saved file and the report. |
| `needs_credit_approval` | Show the user the whole request: summary, credits, phone numbers and balance. Ask for a yes or no. |
| `needs_decision` | Show the user the call Midas wants to run, then `decide SESSION EVENT allow` or `deny` with their answer. |
| `budget_reached` | The session hit its cap on Claude usage ($10 unless set at the start). Ask before raising it with `budget SESSION USD`, then `watch SESSION`. |
| anything else | Tell the user what it says. |

## Credit approval

Apollo credits can't be refunded. Run `approve` only after the user has seen this request and said yes to it in this conversation. A brief that says "go ahead" or an approval of an earlier campaign doesn't count.

```
python scripts/midas.py approve SESSION 54              # the credits the user agreed to
python scripts/midas.py approve SESSION 54 --phones 30  # only if they also agreed to phone numbers
python scripts/midas.py decline SESSION "Too many credits, keep it under 30"
```

The script blocks spending past the approved number, so a second request can come later if the campaign needs more. Treat it as a new question.

Answer Midas only with what the user told you. Don't fill in a client's name, limits or exclusions yourself.

## If it isn't set up

If the script says Midas isn't set up or the sign-in is refused, point the user to `agents/midas/README.md` in the sales-stack repository. Never ask for a key or password in the chat.
