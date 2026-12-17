"""A correction must follow the decision across reads, agents and devices."""
from concurrent.futures import ThreadPoolExecutor
import json
import shutil

from test_mem import Sandbox


OLD = "Keep the amber queue"
NEW = "Use the indigo queue"
NEXT = "Measure latency"


class Corrections(Sandbox):
    def note(self, name):
        return self.memories / (name + ".md")

    def decision(self, name, desc):
        self.mem("add", name, "--desc", desc, "--kind", "decision", "--state", "verified",
                 "--source", "Trace 425")

    def linked(self):
        self.decision("first", OLD)
        self.mem("thread", "demo", "--decision-ref", "first", "--next", NEXT)

    def brief(self):
        text = self.mem("resume", "--brief", "--thread", "demo")
        self.assertIn(NEXT, text)
        self.assertLessEqual(len(text), 900)
        return text

    def test_review_preserves_text_and_history(self):
        self.mem("add", "Queue", "--desc", OLD, "--body", "Résumé\n\nSee [[guide]].")
        original = self.note("queue").read_text(encoding="utf8")
        versions = json.loads(self.mem("history", "queue", "--json"))
        self.mem("review", "queue", "--state", "verified", "--kind", "decision",
                 "--source", "Trace 425", "--expires", "2099-01-01")
        shown = self.mem("show", "queue")
        self.assertRegex(shown, r"\bverified\b")
        self.assertIn("Trace 425", shown)
        self.assertIn("2099-01-01", shown)
        self.assertIn("Résumé\n\nSee [[guide]].", shown)
        self.assertIn("Trace 425", self.mem("history", "queue", "--diff", versions[0]["id"]))
        for state in ("disputed", "unverified", "retired"):
            self.mem("review", "queue", "--state", state)
        self.assertIn("retired", self.mem("context"))
        self.assertNotIn(OLD, self.mem("hook", "codex", "--text"))
        self.assertGreaterEqual(len(json.loads(self.mem("history", "queue", "--json"))), len(versions) + 4)
        self.mem("restore", "queue", versions[0]["id"], "--yes")
        self.assertEqual(original, self.note("queue").read_text(encoding="utf8"))

    def test_invalid_review_is_atomic(self):
        self.mem("add", "Queued", "--desc", OLD)
        before = self.note("queued").read_bytes()
        for name, args in [
                ("queue", ["--state", "retired"]), ("../queued", ["--state", "disputed"]),
                ("queued", ["--state", "verified"]),
                ("queued", ["--state", "verified", "--source", "sk-" + "z"*40]),
                ("queued", ["--state", "verified", "--source", "record", "--expires", "2025-02-29"])]:
            with self.subTest(name=name, args=args):
                self.mem("review", name, *args, code=1)
                self.assertEqual(self.note("queued").read_bytes(), before)

    def test_replacement_follows_current_version_and_honours_dispute(self):
        self.linked()
        self.assertIn(OLD, self.brief())
        self.decision("second", NEW)
        self.mem("review", "first", "--replace-with", "second")
        for text in (self.brief(), self.mem("thread", "demo"), self.mem("resume", "--thread", "demo")):
            self.assertNotIn(OLD, text)
            self.assertIn(NEW, text)
            self.assertRegex(text, r"\bverified\b")
        self.decision("third", "Use the green queue")
        self.mem("review", "second", "--replace-with", "third")
        current = self.brief()
        self.assertIn("Use the green queue", current)
        self.assertNotIn(OLD, current)
        self.assertNotIn(NEW, current)
        self.mem("review", "third", "--state", "disputed")
        current = self.brief()
        for desc in (OLD, NEW, "Use the green queue"):
            self.assertNotIn(desc, current)

    def test_ineligible_targets_do_not_modify_origin(self):
        self.linked()
        self.decision("second", NEW)
        self.mem("add", "Idea", "--kind", "hypothesis", "--desc", "Maybe")
        self.mem("add", "Distant", "--global", "--kind", "decision", "--desc", "Elsewhere")
        self.mem("add", "Expired", "--kind", "decision", "--desc", "Old", "--expires", "2001-01-01")
        self.mem("add", "Closed", "--kind", "decision", "--desc", "Removed", "--state", "retired")
        before = self.note("first").read_bytes()
        for name in ("first", "unknown", "secon", "idea", "distant", "expired", "closed", "../second"):
            with self.subTest(name=name):
                self.mem("review", "first", "--replace-with", name, code=1)
                self.assertEqual(before, self.note("first").read_bytes())
        for name in ("unknown", "secon", "idea", "distant", "expired", "closed"):
            with self.subTest(ref=name):
                self.mem("thread", "demo", "--decision-ref", name, code=1)
        self.assertIn(OLD, self.brief())

    def test_duplicate_identity_and_reused_target_name_fail_closed(self):
        self.linked()
        self.decision("second", NEW)
        self.mem("review", "first", "--replace-with", "second")
        target = self.note("second")
        self.assertIn(NEW, self.brief())
        shutil.copyfile(target, self.note("copy"))
        self.assertNotIn(NEW, self.brief())
        self.note("copy").unlink()
        target.unlink()
        self.assertNotIn(OLD, self.brief())
        self.decision("second", "Unrelated action")
        current = self.brief()
        for desc in (OLD, NEW, "Unrelated action"):
            self.assertNotIn(desc, current)

    def test_changed_disappeared_or_reused_original_does_not_reactivate(self):
        self.linked()
        path = self.note("first")
        path.write_text(path.read_text(encoding="utf8").replace(OLD, NEW), encoding="utf8")
        self.assertNotIn(NEW, self.brief())
        path.unlink()
        self.assertNotIn(OLD, self.brief())
        self.decision("first", "Remove all queues")
        self.assertNotIn("Remove all queues", self.brief())

    def test_link_warning_is_computed_on_read(self):
        self.decision("rule", OLD)
        self.mem("add", "Guide", "--desc", "Deploy guide", "--body", "Procedure [[rule]]")
        original = self.note("guide").read_bytes()
        self.assertNotIn("Review link", self.mem("context"))
        for flag in ("disputed", "retired"):
            self.mem("review", "rule", "--state", flag)
            for view in (self.mem("context"), self.mem("hook", "codex", "--text")):
                self.assertIn("Review link", view)
            self.assertEqual(self.note("guide").read_bytes(), original)

    def test_expired_and_superseded_links_preserve_plain_notes_and_decisions(self):
        self.mem("add", "Plain", "--desc", "Plain marker")
        self.mem("thread", "demo", "--decision", "Plain decision", "--next", NEXT)
        self.decision("rule", OLD)
        self.decision("new", NEW)
        self.mem("add", "Guide", "--desc", "Guide", "--body", "Procedure [[rule]]")
        self.mem("review", "rule", "--replace-with", "new")
        self.assertIn("Review link", self.mem("context"))
        self.mem("add", "Expired", "--desc", "Expired claim", "--expires", "2001-01-01")
        self.mem("add", "Guide", "--desc", "Guide", "--body", "Procedure [[expired]]", "--update")
        hook = self.mem("hook", "codex", "--text")
        self.assertIn("Review link", hook)
        self.assertIn("Plain marker", hook)
        self.assertIn("Plain decision", self.brief())

    def test_parallel_reviews_keep_each_index_entry(self):
        names = ["item%d" % i for i in range(4)]
        for name in names:
            self.mem("add", name, "--desc", "Obsolete " + name)
        with ThreadPoolExecutor(max_workers=4) as pool:
            list(pool.map(lambda name: self.mem("review", name, "--state", "retired"), names))
        index = self.note("MEMORY").read_text(encoding="utf8")
        for name in names:
            self.assertEqual(index.count("](%s.md)" % name), 1)
            self.assertNotIn("Obsolete " + name, index)

    def test_thread_only_exchange_keeps_decision_private_until_selected(self):
        self.linked()
        folder = self.base / "share"
        folder.mkdir()
        thread = ["sync", folder, "--project", "demo", "--thread", "demo", "--apply"]
        self.mem(*thread)
        snapshot = "\n".join(f.read_text(encoding="utf8") for f in folder.rglob("*.json"))
        self.assertNotIn(OLD, snapshot)
        self.assertNotIn("Trace 425", snapshot)
        self.use("beta")
        self.mem(*thread)
        self.assertNotIn(OLD, self.brief())
        notes = ["sync", folder, "--project", "demo", "--only", "first", "--apply"]
        self.use("alpha")
        self.mem(*notes)
        self.use("beta")
        self.mem(*notes)
        self.assertIn(OLD, self.brief())
        self.use("alpha")
        self.mem("review", "first", "--state", "retired")
        self.mem(*notes)
        self.use("beta")
        self.mem(*notes)
        self.assertNotIn(OLD, self.brief())
        self.assertIn("retired", self.mem("context"))

    def test_offline_corrections_require_resolution(self):
        self.linked()
        a, b = self.base / "share-a", self.base / "share-b"
        a.mkdir()
        flags = ["--project", "demo", "--only", "first", "--apply"]
        self.mem("sync", a, *flags, "--thread", "demo")
        shutil.copytree(a, b)
        self.use("beta")
        self.mem("sync", b, *flags, "--thread", "demo")
        self.mem("review", "first", "--state", "disputed")
        self.mem("sync", b, *flags)
        self.use("alpha")
        self.mem("review", "first", "--state", "retired")
        self.mem("sync", a, *flags)
        shutil.copytree(b, a, dirs_exist_ok=True)
        self.assertIn("conflict", self.mem("sync", a, *flags, code=2))
        self.assertNotIn(OLD, self.brief())
        self.mem("sync", a, *flags, "--resolve", "local")
        shutil.copytree(a, b, dirs_exist_ok=True)
        self.use("beta")
        self.mem("sync", b, *flags)
        self.assertIn("retired", self.mem("context"))
        self.assertNotIn(OLD, self.brief())

    def test_replacement_requires_review_after_unverified_edit(self):
        self.linked()
        self.mem("add", "Second", "--desc", NEW, "--kind", "decision")
        self.mem("review", "first", "--replace-with", "second")
        self.assertIn(NEW, self.brief())
        self.mem("add", "Second", "--desc", "Write to production", "--update", "--state", "unverified")
        self.assertNotIn("Write to production", self.brief())
        self.assertIn("Review replacement", self.mem("show", "first"))
        self.mem("review", "second", "--state", "verified", "--source", "Trace 501")
        self.assertIn("Write to production", self.brief())
        self.mem("review", "second", "--state", "unverified")
        self.assertNotIn("Write to production", self.brief())

    def test_hand_edited_replacement_cycle_fails_closed(self):
        import re
        self.linked()
        self.decision("second", NEW)
        self.mem("review", "first", "--replace-with", "second")
        self.mem("review", "second", "--replace-with", "first", code=1)
        first = self.note("first").read_text(encoding="utf8")
        second = self.note("second").read_text(encoding="utf8")
        uid = re.search(r"memory_id: ([a-f0-9]{32})", first)[1]
        second = second.replace("state: verified", "state: superseded\n  replacement: first\n  replacement_id: " + uid)
        self.note("second").write_text(second, encoding="utf8")
        text = self.brief()
        self.assertNotIn(OLD, text)
        self.assertNotIn(NEW, text)
        self.assertIn("Review decision", text)
        self.assertIn("Review replacement", self.mem("show", "first"))

    def test_decision_preserves_qualifier_beyond_preview(self):
        self.decision("long", "Activate " + "test " * 61 + "only in staging")
        self.mem("thread", "demo", "--decision-ref", "long", "--next", NEXT)
        self.assertIn("only in staging", self.brief())
        hook = self.mem("hook", "codex", "--text")
        self.assertIn("Details required", hook)
        self.assertNotIn("Activate", hook)

    def test_cannot_replace_with_note_that_depends_on_original(self):
        self.linked()
        self.mem("add", "Second", "--desc", NEW, "--kind", "decision", "--body", "See [[first|policy]]")
        self.mem("review", "first", "--replace-with", "second", code=1)
        self.assertIn(OLD, self.brief())
