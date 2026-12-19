# Changelog

## 2.9.0

- Compare a note excerpt with one already open Aside tab and keep a dated, revision-bound observation. Test the restricted MCP service in Agents.

## 2.8.0

- Control Aside sessions in Live with a short-lived confirmation and a second check of the account and session. Save a handoff in a selected folder.

## 2.7.0

- Connect Aside on demand. List non-private sessions, search its memory alongside local results and save selected observations with a source. Share individual excerpts through a restricted read-only MCP server.

## 2.6.0

- Filter duplicate Codex startup deliveries. In a shared home folder, show a topic picker when recent sessions compete.
- Shorten the generated instructions and keep detailed examples in the shared skill.
- Inspect settings with `mem doctor --read-only` or `mem doctor --instructions`. Preview changes with `mem install --dry-run`. All three support `--json`.
- Run the same release checks locally and in CI with `python3 scripts/check.py`. Use `--quick` for focused feedback.

## 2.5.1

- The hub separates navigation from search and actions. Use a compact view switcher on small screens. Handoffs now show a timeline with the project and agent.
- Open **Before acting** from the toolbar in all nine hub views, from a handoff or from the details of a live session linked to a project.
- Find a project or global memory by title, file name or folder. Check an open memory directly or choose another one. The check leaves the note unchanged and never executes an action.

## 2.5.0

- Check a memory before explaining, testing, changing, publishing or deleting with `mem check`, **Before acting** in the hub or the read-only MCP tool `memoire_verifier`.
- Optionally record a primary source identifier, a revision and an exact scope. Compare direct observations or a local file digest from the CLI. Recheck a previous fingerprint with `--expect`.
- Flag changed evidence, duplicate identities, replacements, missing links, potential conflicts and repeated origins. A match grants no permission. No check runs automatically at handover.
- Keep existing Markdown and short handovers. Run `mem install` to refresh agent guidance, then `mem doctor` to check the installation.

## 2.4.0

- Review project memories from the local hub or with `mem review`. Verify, dispute, retire and replace notes with revision history and stale-write checks.
- Link decisions using `--decision-ref`. Short handovers and thread summaries follow replacements within the project and flag missing, changed, ambiguous or disputed references.
- Warn readers about affected Markdown links. Preserve transcripts, free-text checkpoints and prior revisions. Sync referenced notes explicitly when moving between machines.

## 2.3.0

- Pick up a single session with `mem resume --brief` or the local MCP resume tool. Named threads are optional.
- Use one compact handover at startup and on demand. Preserve whole statements, cite the source and flag missing detail before action.
- Skip global reindexing during startup and short resume. Read bounded excerpts from large JSONL logs. Run `mem install` to refresh agent instructions.

## 2.2.0

- Mark observations, hypotheses and decisions in Markdown. Record a source and optional expiry. Verification is tied to the checked content and its date.
- Keep custom metadata during updates and flag disputed, expired and changed claims across startup, search, MCP, indexes and the local hub.
- Preserve the beginning and end of long answers with an explicit warning when an excerpt is incomplete.

## 2.1.0

- Monitor local agent processes on macOS and Linux with `mem monitor` or **Live** in `mem ui`. Optional sampling every 15 seconds tracks CPU, memory, child processes and alerts with a rolling 24-hour history excluded from sync.
- Open the matching conversation, thread, memories or network from **Live**. Follow live badges back to the session or filtered list. The hub shows CPU as a share of the machine. CLI process and group percentages use 100% per logical core.
- Inspect local OrbStack container usage on demand on macOS. Container names and metrics stay outside the monitor history.
- Start, stop or restart monitoring from the hub. On macOS, preview and confirm actions to stop or restart eligible sessions, reopen saved conversations in Terminal or open supported applications. The separate `mem monitor close PID` command requires a hook-confirmed session and 30 quiet minutes.

## 2.0.0

- Preview and sync selected Markdown memories and named thread checkpoints through an existing private shared folder. Resolve conflicting edits explicitly, including changes made while offline.
- Keep raw transcripts local. Use `mem --version` to check the installed release.
- Upgrade an existing checkout with `git pull --ff-only`, then run `mem install` and `mem doctor`. Keep the new `bin/memlib` directory with the launcher.
- See the [English guide](docs/v2.md) or [guide français](docs/v2.fr.md).

### 1.4.0

- Review duplicate, stale or conflicting memories and unresolved links.
- Compare local revisions in the hub or CLI and preview a restore before writing.
- Explore work by status and open the source session for each checkpoint.

### 1.3.0

- Rank memories and conversations together with bilingual concepts, spelling tolerance and optional offline word vectors. Keep literal matching with `--exact`.

### 1.2.0

- Connect sessions across agents in a named thread. Track goals, decisions, progress, files, blockers and next steps with source references.

### 1.1.0

- Scope handoff notes to sessions, resolve IDs independently of the recent list, reject ambiguous prefixes, include the original request on resume and keep Markdown index entries up to date.
