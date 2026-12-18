# Reviewing mem

Review the change from the user's perspective. Cite the failing condition, file and line, how to reproduce it on invented data, and the smallest repair.

- Treat a leaked note, transcript, token or private path, a write from a preview, a wrong-session action or a lost warning as a release blocker.
- Check what happens when a source changes, an agent is missing, a second process starts or state is unreadable. An absent result cannot prove success.
- Keep handoff bounded and local. A permission decision must remain separate from a memory check.
- Review edits to checks, installer targets and CI separately. Compare acceptance criteria with the previous trusted revision. Do not approve a weaker assertion solely because CI passes.
- Require the full check on the current revision and an independent review for changes to trust, evidence, startup or process controls. Report unresolved risks. On a second pass inspect the fixes and their consequences.
