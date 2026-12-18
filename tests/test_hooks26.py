"""Synthetic Codex starts with multiple trusted hooks and multiple topics."""
from concurrent.futures import ThreadPoolExecutor
import json
import sqlite3

from test_mem import Sandbox


class Startup(Sandbox):
    def call(self, sid="example-session", source="startup", folder=None, **env):
        data = {"session_id": sid, "source": source, "cwd": str(folder or self.project),
                "hook_event_name": "SessionStart"}
        return json.loads(self.mem("hook", "codex", inp=json.dumps(data), **env))

    def test_simultaneous_hooks_share_one_delivery(self):
        homes = [self.home / ".codex", self.home / "other-profile"]
        with ThreadPoolExecutor(max_workers=4) as pool:
            replies = list(pool.map(lambda folder: self.call(CODEX_HOME=str(folder)), homes * 2))
        self.assertEqual(replies.count({}), 3)
        reply, = [r for r in replies if r]
        self.assertIn("Memory shared", reply["hookSpecificOutput"]["additionalContext"])

    def test_resume_clear_and_new_session_are_independent(self):
        self.assertTrue(self.call())
        self.assertFalse(self.call())
        self.assertTrue(self.call(source="resume"))
        self.assertTrue(self.call(source="clear"))
        self.assertTrue(self.call(sid="other-session"))
        self.assertTrue(self.call(folder=self.home))
        self.assertTrue(self.call(sid=""))
        self.assertTrue(self.call(sid=""))
        # Simulate an expired window without waiting in the test suite.
        db = self.hub / ".cache/codex-start.sqlite"
        self.assertNotIn(b"example-session", db.read_bytes())
        conn = sqlite3.connect(str(db))
        try:
            with conn:
                conn.execute("UPDATE starts SET stamp = 0")
        finally:
            conn.close()
        self.assertTrue(self.call())

    def test_previews_other_agents_and_cache_failures(self):
        data = json.dumps({"session_id": "example-session", "cwd": str(self.project)})
        for _ in range(2):
            self.assertIn("Memory shared", self.mem("hook", "codex", "--text", inp=data))
            self.assertIn("additionalContext", self.mem("hook", "claude", inp=data))
        self.assertFalse((self.hub / ".cache/codex-start.sqlite").exists())
        self.hub.mkdir(exist_ok=True, parents=True)
        (self.hub / ".cache").write_text("cache unavailable")
        self.assertTrue(self.call())
        self.assertTrue(self.call())
        (self.hub / ".cache").unlink()
        (self.hub / ".cache").mkdir()
        (self.hub / ".cache/codex-start.sqlite").write_text("invalid database")
        self.assertTrue(self.call())
        self.assertTrue(self.call())

    def test_home_does_not_choose_between_unrelated_topics(self):
        self.project = self.home
        self.session("12345678-a", "Invoices", 300, agent="codex")
        self.session("12345678-b", "Portal", 200, agent="codex")
        self.mem("thread", "portal", "--link", "12345678-b", "--next", "Review the invoice export")
        self.mem("handoff", "Leave the portal untouched", "--id", "12345678-b")
        for lang, warning in (("en", "Details required"), ("fr", "Détail requis")):
            hook = self.mem("hook", "codex", "--text", MEM_LANG=lang)
            for item in ("Invoices", "Portal", "12345678-a", "12345678-b", "portal",
                         "mem resume --brief --id", warning):
                self.assertIn(item, hook)
            for item in ("Answer", "Leave the portal", "Review the invoice"):
                self.assertNotIn(item, hook)
        selected = self.mem("resume", "--brief", "--id", "12345678-b")
        self.assertIn("Answer 12345678-b", selected)
        self.assertIn("Leave the portal untouched", selected)
        self.assertNotIn("Invoices", selected)
        # Exclude the current session before judging ambiguity.
        single = self.call(sid="12345678-a")["hookSpecificOutput"]["additionalContext"]
        self.assertIn("Leave the portal untouched", single)
        # Two sessions explicitly linked to the same topic are not ambiguous.
        self.mem("thread", "portal", "--link", "12345678-a")
        self.assertIn("Leave the portal untouched", self.mem("hook", "claude", "--text"))

    def test_smaller_generated_blocks_and_on_demand_skill(self):
        (self.home / ".agents/skills").mkdir(parents=True)
        for lang in ("fr", "en"):
            self.mem("install", "--no-hooks", "--lang", lang, MEM_LANG=lang)
            block = (self.home / ".claude/CLAUDE.md").read_text(encoding="utf8")
            skill = (self.home / ".agents/skills/memoire-partagee/SKILL.md").read_text(encoding="utf8")
            self.assertIn("memoire-partagee:begin v8", block)
            self.assertLess(len(block), 1350)
            for item in ("mem handoff", "mem check", "secret", "mem resume --brief", "--state verified"):
                self.assertIn(item, block)
            for item in ("--decision-ref", "--link", "mem review", "mem search", "--global"):
                self.assertIn(item, skill)
            self.assertNotIn("at the start of a task", skill.split("---")[1])
            self.assertNotIn("en début de tâche", skill.split("---")[1])
