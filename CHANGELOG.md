# Changelog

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
