# Midas

Midas is a [Claude managed agent](https://platform.claude.com/docs/en/managed-agents/overview) that runs the skills in this repository. Send it a client brief, approve the Apollo credits, and it returns a checked lead spreadsheet.

| File | What it is |
|---|---|
| `agent.md` | Midas' instructions, model, skills and allowed Apollo tools |
| `environment.yaml` | The sandbox it works in, which can reach only Apollo |
| `vault.yaml` | The container for its Apollo sign-in (no secrets in the file) |
| [`.claude/skills/midas`](../../.claude/skills/midas/SKILL.md) | The skill that makes Claude Code hand work to Midas |

## Set up once

Run these on your own computer, from the root of this repository. You need a Claude Console account with billing, which is separate from claude.ai.

1. Install the `ant` command line tool (2.18.0 or later) and the Python SDK, then sign in:
   ```sh
   curl -fsSL https://platform.claude.com/install/ant.sh | sh   # Mac and Linux; for Windows see below
   pip install 'anthropic>=2.19'
   ant auth login   # or set ANTHROPIC_API_KEY, ant CLI: https://platform.claude.com/docs/en/cli-sdks-libraries/cli/quickstart
   ```
   On Windows, download the zip for your computer from the [`ant` releases page](https://github.com/anthropics/anthropic-cli/releases), unzip it, and put the folder with `ant.exe` on your `Path`. Run the other commands in PowerShell.
2. Create Midas. The first command only shows the plan:
   ```sh
   ant apply --dry-run -v agents/midas/agent.md agents/midas/environment.yaml agents/midas/vault.yaml
   ant apply agents/midas/agent.md agents/midas/environment.yaml agents/midas/vault.yaml
   ```
   This writes `claude-lock.json` with the IDs. Commit it, or the next run creates duplicates.
3. Connect Apollo. In the [Claude Console](https://platform.claude.com), open Vaults, then Midas, and add an MCP credential for `https://mcp.apollo.io/mcp`. Anyone in that Console workspace can use the vault, so use a workspace you trust.
4. To use Midas from any folder, link its skill into your Claude Code skills:
   ```sh
   mkdir -p ~/.claude/skills && ln -s "$PWD/.claude/skills/midas" ~/.claude/skills/midas
   ```
   On Windows:
   ```powershell
   New-Item -ItemType Directory -Force "$HOME\.claude\skills" | Out-Null
   New-Item -ItemType Junction -Path "$HOME\.claude\skills\midas" -Target "$PWD\.claude\skills\midas"
   ```

## Use it

In Claude Code, mention Midas or ask for what its skills do, such as "find 30 CFOs at UAE logistics companies for Acme". Without Claude Code, run `.claude/skills/midas/scripts/midas.py --help`.

A managed agent doesn't listen for its name by itself. The `midas` skill does that, so Midas starts only where that skill is installed.

## What it can spend

- **Apollo credits:** Midas can't run a paid Apollo call until you approve a limit, and `midas.py` blocks calls past it. Each call counts at its maximum cost. Phone numbers have a separate limit on how many are requested, because Apollo charges extra for each number found.
- **Claude usage:** each campaign is capped at $10 at list price. Change it with `start --budget 20`. The last model request can go slightly over.
- **Async tools** are on, so Midas can answer you while its calls run. This can add some cost. To turn them off, change `async_tools` in `midas.py` to `disabled`.

It can't send emails, start sequences or use waterfall enrichment.

## Add another skill

Add the skill's folder under `skills/`, list it under `skills:` in `agent.md`, enable any tools it needs, and add its topics to the description in `.claude/skills/midas/SKILL.md`. Then run the `ant apply` commands again.
