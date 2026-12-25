# sales-stack

Skills and tools for sales and lead generation.

## Agents

| Agent | What it does |
|---|---|
| [Midas](agents/midas/README.md) | A Claude managed agent that runs the skills below. Send a client brief, approve the Apollo credit spend, and get back a checked lead spreadsheet. |

## Skills

| Skill | What it does |
|---|---|
| [Apollo Lead Gen Playbook](skills/apollo-lead-gen-playbook/SKILL.md) | Runs a lead generation campaign in Apollo.io for any client, industry and country: asks intake questions, finds and qualifies companies and decision-makers (verified emails only, exact contacts per company, no repeat leads per client), saves them to an Apollo list named `ClientName_Industry_JobTitle_YYYY-MM-DD` and delivers a spreadsheet. |

### Install a skill

Zip the skill's folder (for example `skills/apollo-lead-gen-playbook/`) and upload it where you manage
your skills in Claude, or copy the folder into `~/.claude/skills/` for Claude Code.
