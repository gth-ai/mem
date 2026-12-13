<div align="center">

<img src="docs/img/logo.svg" width="88" alt="">

# mem

**One shared memory for every coding agent on your machine.**

Claude Code, Codex, Antigravity, Gemini CLI, Grok, Hermes, OpenClaw: switch agents without explaining anything twice.

<b>English</b> | <a href="README.fr.md">Français</a>

<a href="https://github.com/gth-ai/mem/actions/workflows/test.yml"><img src="https://github.com/gth-ai/mem/actions/workflows/test.yml/badge.svg" alt="tests"></a>
<a href="LICENSE"><img src="https://img.shields.io/badge/license-MIT-1d5c58" alt="MIT license"></a>
<img src="https://img.shields.io/badge/python-3.9%2B-1d5c58" alt="Python 3.9+">
<img src="https://img.shields.io/badge/dependencies-none-1d5c58" alt="no dependencies">
<img src="https://img.shields.io/badge/platform-macOS%20%7C%20Linux%20%7C%20Windows-555" alt="macOS, Linux and Windows">
<img src="https://img.shields.io/badge/languages-English%20%7C%20French-555" alt="English and French">

<br><br>

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="docs/img/network-memories-en-dark.png">
  <img src="docs/img/network-memories-en-light.png" alt="Network of memories linking to each other" width="760">
</picture>

<sub>The hub's Network view: memories and the <code>[[name]]</code> links between them.</sub>

</div>

I use several coding agents on the same machine: Claude Code, Codex, Antigravity, Gemini CLI, Grok, Hermes, OpenClaw. Each one keeps its own memory and its own history, so switching from one to another meant explaining everything again. `mem` fixes that. Every agent reads and writes the same Markdown memory, and any agent can pick up where another one stopped, in the same folder, without asking me for the context.

- **One memory, plain files.** Memories are Markdown files with a small front matter. They stay where each agent already writes them; `mem` links and indexes them in `~/.agents/memory`.
- **Resume a task.** Select one session by ID or topic, or follow several sessions in a named thread. Decisions and next steps link back to their sources.
- **Every agent knows about it.** `mem install` adds a short instruction block to each agent's global instructions, a startup hook where the agent supports one, and a read-only MCP server for agents without a terminal.
- **A local hub to look at it.** `mem ui` opens a read-only page on `127.0.0.1`: memories, agent activity on one timeline, a network view of which agent works where and which memories link to each other, connection status, handoff notes.
- **Local by default.** Python 3.9 or newer, standard library only. Optional sync uses a private folder you choose.
- **French or English**, for the messages, the instructions written to the agents and the page.

## New in v2.0

Find a conversation by topic, link it to another agent’s session and see decisions in the hub. Review potential conflicts, compare revisions and restore a memory. You can also sync selected items between machines.

**[v2.0 guide and upgrade instructions](docs/v2.md)** · [Changelog](CHANGELOG.md)

![Demo handoff between Claude Code and Codex](docs/img/threads-en.png)

## A look at the hub

All screenshots come from a fictional hub built by [`docs/demo/make_demo_home.py`](docs/demo/make_demo_home.py).

<table>
<tr>
<td width="50%" valign="top">

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="docs/img/overview-en-dark.png">
  <img src="docs/img/overview-en-light.png" alt="Overview: what the memory holds and how agents hand work over">
</picture>

<sub>Overview: what the memory holds and how agents hand work over</sub>

</td>
<td width="50%" valign="top">

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="docs/img/activity-en-dark.png">
  <img src="docs/img/activity-en-light.png" alt="Activity: every agent's sessions on one timeline">
</picture>

<sub>Activity: every agent's sessions on one timeline</sub>

</td>
</tr>
<tr>
<td width="50%" valign="top">

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="docs/img/memories-en-dark.png">
  <img src="docs/img/memories-en-light.png" alt="Memories: reading, clickable links, file path">
</picture>

<sub>Memories: reading, clickable links, file path</sub>

</td>
<td width="50%" valign="top">

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="docs/img/network-agents-en-dark.png">
  <img src="docs/img/network-agents-en-light.png" alt="Network: who works where, and folders shared by several agents">
</picture>

<sub>Network: who works where, and folders shared by several agents</sub>

</td>
</tr>
</table>

## Install

```sh
git clone https://github.com/gth-ai/mem.git ~/.agents/mem
python3 ~/.agents/mem/bin/mem install --lang en --name "Your first name"
```

On Windows (PowerShell):

```powershell
git clone https://github.com/gth-ai/mem.git $HOME\.agents\mem
py $HOME\.agents\mem\bin\mem install --lang en --name "Your first name"
```

`--name` is how the instructions refer to you ("Sam should never have to repeat..."); it defaults to "the user". `mem install` links `~/.local/bin/mem` to the script (on Windows it writes `mem.cmd` and `mem` there, like npm does): make sure `~/.local/bin` is on your `PATH`. Then check everything with:

```sh
mem doctor
```

Running `mem install` again is safe: it only adds what is missing and updates what is outdated.

**Codex** asks a human to approve every hook once: open Codex, choose "Review hooks", press `t` on `mem hook codex`. `mem doctor` tells you when this is still to do.

## Use

```
mem                     context of the current folder (memories + latest work by any agent)
mem resume              pick up the work another agent left here (one thread at a time)
mem search <words>      search every memory of every project
mem show <name>         read a memory
mem add "<title>" --desc "<one line>" --body "<details>"   save a durable fact (--global: valid everywhere)
mem handoff "<state, next step, blockers>"                  leave a note before switching agents
mem thread              list named project threads
mem resume --thread NAME      resume a checkpoint and its latest linked session
mem search --sessions WORDS   also search recent conversations
mem audit               list memories to review
mem history NAME        show versions
mem restore NAME VERSION      preview a restore
mem sync --help         select items to exchange
mem sessions            recent sessions, all agents, all projects
mem ui                  open the hub in the browser
mem doctor              check every connection
mem uninstall           show what install added; --yes removes it
```

What another agent sees when it picks up work in a folder (`mem resume`, from the demo hub):

```
# Resume: ~/code/acme-api

## Handoff note left 12 min ago by Claude Code

Rate limiter merged. Next: load test on staging with 200 req/min. Blocker: staging DB is small.

## Thread resumed: the most recent in this folder

### Claude Code, today 11:01: “Add rate limiting to the public API”

Latest requests from the user (most recent last):
- Add rate limiting to the public API
- Make it 100 per minute per key

Latest answer from the agent:

> Rate limiting is in place in the middleware, with tests. Next: a load test on staging.

## Other threads in this folder (not loaded: titles only)

- yesterday 17:01 · Codex · “Review the auth module before the release” · id 96a94cb2
```

In practice the agents run these commands themselves: the instruction block tells them to look at the memory before assuming anything, to run `mem resume` when you say "continue" or come from another agent, and to save durable facts with `mem add`. `mem add` refuses text that looks like a secret (keys, tokens): the memory holds where to find a secret, never the secret.

## What `mem install` changes

Only agents that are present on the machine are touched. Every file it edits gets a copy in `~/.agents/memory/.backups/`, except files that may hold tokens (Gemini, Hermes, OpenClaw settings), which are edited in place and never copied.

| Agent | Instructions | Startup context | Other |
|---|---|---|---|
| Claude Code | block in `~/.claude/CLAUDE.md` | `SessionStart` hook in `~/.claude/settings.json` | its own auto-memory is the main store |
| Codex | block in `~/.codex/AGENTS.md` | `SessionStart` hook in `~/.codex/hooks.json` (needs your approval once) | Orca accounts too, if present |
| Antigravity | rule file `~/.gemini/config/rules/memoire-partagee.md` | hook in `~/.gemini/config/hooks.json` | |
| Gemini CLI | short block in `GEMINI.md`, if the file exists | hook in `~/.gemini/settings.json` | read-only MCP server `memoire-partagee`, marked as trusted |
| Grok | rule file `~/.grok/rules/memoire-partagee.md` | hook on the first tool call | allow rules in `~/.grok/config.toml` for the read-only commands (`mem context`, `search`, `show`, `resume`, `sessions`, `list`); `mem add` and `mem handoff` still ask |
| Hermes, OpenClaw | | | read-only MCP server `memoire-partagee` |
| Agents that read skills | | | skill in `~/.agents/skills/memoire-partagee` |

Blocks sit between `memoire-partagee:begin` and `memoire-partagee:end` markers, so the rest of each file is never touched. The MCP server only offers reading tools (`memoire_chercher`, `memoire_lire`, and `memoire_reprise` for agents that resume work).

## Uninstall

```sh
mem uninstall          # lists everything install added, changes nothing
mem uninstall --yes    # removes it
```

This removes the blocks, rule files, hooks, MCP entries, Grok allow rules, the skill and the `mem` link, and stops the page. Memories stay in each agent's folders, and the hub `~/.agents/memory` stays too (index, handoff notes, settings): delete that folder if you want it gone. Codex keeps a record of the hook approval in its `config.toml`; it has no effect once the hook is gone.

## Settings

`mem install --lang` and `--name` write `~/.agents/memory/config.json`:

```json
{ "lang": "en", "user": "Sam" }
```

Optional key: `"no_em_dash": true` replaces em dashes with colons in the notes `mem` writes. Environment variables override the file: `MEM_LANG` (`fr` or `en`), `MEM_USER`, `MEM_HUB` (another hub folder), `MEM_PORT` (page port, default 7717), `MEM_NO_UI=1` (do not start the page from startup hooks).

## The page

`mem ui` serves the hub on `http://127.0.0.1:7717/`. It listens on this machine only, refuses requests addressed to any other host name, is read-only and only opens memories that are in the index. It restarts by itself when a Claude Code, Antigravity or Gemini CLI session starts; `mem ui --stop` stops it for good.

## Status

The [regression suite](tests/test_mem.py) covers threads, retrieval, revisions and two simulated machines.

I use it every day on macOS with the agents listed above. On every push, [`tests/smoke.py`](tests/smoke.py) runs on macOS, Linux and Windows with Python 3.9 and 3.12: it builds the demo hub, then checks install, doctor, resume, search, add, handoff, the startup hook run exactly as written into Claude Code's settings (cmd and bash on Windows), the MCP server as registered, the `mem` command from cmd, PowerShell and bash, the page, and uninstall. On Linux and Windows that proves mem works with files laid out the way it expects; I don't use agents there day to day, so where an agent stores its files on those systems is less tested than on macOS. Agents change their file formats often: if `mem doctor` reports something wrong after an agent update, please open an issue.

## License

MIT, see [LICENSE](LICENSE).
