---
name: verify
description: Verify a change in mem before reporting success, especially startup, checks, permissions and cross-agent handoffs. Use a disposable home.
---

Run commands from a trusted checkout with Python 3.9 or newer. Use `py` on Windows.

1. Define what should change and what must remain true. Reproduce the original failure with invented notes in a temporary directory. Never run a test installation against a user's home.
2. During fixes use `python3 scripts/check.py --quick` and the focused regression for the change. Before release run `python3 scripts/check.py` on the final revision. Require a zero exit, actual tests and the final success marker. Record the result, test count, revision and remaining gaps. Rerun after source changes.
3. Exercise a real success and a refusal. For example, compare explicit thread selection with an ambiguous start, or a matching target with an out-of-scope request. Diagnostics and previews must leave the fake home unchanged.
4. For UI edits use the fictional hub in `docs/demo` and the cases in `tests/hub_ui.js`. Follow the operator's browser policy. Never exercise process controls against real sessions. Disclose unavailable checks.
5. Fix causes within scope and rerun. Stop after the second identical failure without progress or three unsuccessful cycles. Report blockers. Keep assertions and permission boundaries intact.

Verification grants no authority to publish, stop services or rewrite settings.
