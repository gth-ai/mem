# mem

**One shared memory for every coding agent on your machine.**

[Français](README.fr.md)

I use several coding agents on the same machine: Claude Code, Codex, Antigravity, Gemini CLI, Grok, Hermes, OpenClaw. Each one keeps its own memory and its own history, so switching from one to another meant explaining everything again. `mem` fixes that. Every agent reads and writes the same Markdown memory, and any agent can pick up where another one stopped, in the same folder, without asking me for the context.

- **One memory, plain files.** Memories are Markdown files with a small front matter. They stay where each agent already writes them; `mem` links and indexes them in `~/.agents/memory`.
- **Picking up work.** `mem resume` reads the local session histories of every agent and gives the latest requests and answers of one thread, whichever agent ran it, plus the handoff note left for the next one.
- **Every agent knows about it.** `mem install` adds a short instruction block to each agent's global instructions, a startup hook where the agent supports one, and a read-only MCP server for agents without a terminal.
- **A local hub to look at it.** `mem ui` opens a read-only page on `127.0.0.1`: memories, agent activity on one timeline, a network view of which agent works where and which memories link to each other, connection status, handoff notes.
- **Nothing leaves the machine.** No network calls, no dependencies: one Python file (3.9+, standard library) and a few static files for the page.
- **French or English**, for the messages, the instructions written to the agents and the page.

## Install

```sh
git clone https://github.com/gth-ai/mem.git ~/.agents/mem
python3 ~/.agents/mem/bin/mem install --lang en --name "Your first name"
```

`--name` is how the instructions refer to you ("Sam should never have to repeat..."); it defaults to "the user". `mem install` links `~/.local/bin/mem` to the script: make sure `~/.local/bin` is on your `PATH`. Then check everything with:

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
mem sessions            recent sessions, all agents, all projects
mem ui                  open the hub in the browser
mem doctor              check every connection
mem uninstall           show what install added; --yes removes it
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

I use it every day on macOS with the agents listed above. Linux should mostly work (paths are the same, the page opens with your default browser) but I have not tested it; Windows is not supported. Agents change their file formats often: if `mem doctor` reports something wrong after an agent update, please open an issue.

## License

MIT, see [LICENSE](LICENSE).
