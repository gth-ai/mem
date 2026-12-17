"""A qualification must survive every way an agent can read a memory."""
import json
from test_mem import Sandbox


class Reviews(Sandbox):
    def mcp(self, tool, **args):
        msg = dict(jsonrpc="2.0", id=1, method="tools/call", params=dict(name=tool, arguments=args))
        return json.loads(self.mem("mcp", inp=json.dumps(msg) + "\n"))["result"]["content"][0]["text"]

    def test_expired_not_in_startup_or_indexes_as_a_claim(self):
        self.mem("add", "Timer", "--kind", "decision", "--desc", "Run the obsolete batch",
                 "--expires", "2001-01-01")
        for text in (self.mem("context"), self.mem("list", "--here"), self.mem("hook", "codex", "--text"),
                     (self.hub / "INDEX.md").read_text(encoding="utf8"),
                     (self.memories / "MEMORY.md").read_text(encoding="utf8")):
            self.assertIn("expired", text)
            self.assertNotIn("Run the obsolete batch", text)
        for text in (self.mem("show", "timer"), self.mem("search", "obsolete"),
                     self.mcp("memoire_lire", nom="timer"), self.mcp("memoire_chercher", mots="obsolete")):
            self.assertLess(text.index("expired"), text.index("Run the obsolete batch"))
        self.assertIn("expired", self.mem("hook", "claude", "--text"))
        self.assertIn("expirée", self.mem("hook", "codex", "--text", MEM_LANG="fr"))
        self.assertIn("expired", self.mem("audit", "--json"))

    def test_verification_requires_intent_and_same_content(self):
        self.mem("add", "Build", "--desc", "Stable", "--state", "verified", code=1)
        self.mem("add", "Build", "--desc", "Stable", "--kind", "observation", "--state", "verified",
                 "--source", "CI run #42", "--type", "reference")
        self.assertIn("observation · verified", self.mem("search", "Stable"))
        self.mem("add", "Build", "--update", "--desc", "Changing")
        self.assertIn("changed, recheck", self.mem("context"))
        self.assertIn("reference", self.mem("show", "build"))
        self.assertIn("changed", self.mem("audit", "--json"))
        self.mem("add", "Build", "--update", "--desc", "Changing", "--state", "verified",
                 "--source", "CI run #43")
        self.assertIn("observation · verified", self.mem("hook", "codex", "--text"))
        with (self.memories / "build.md").open("a", encoding="utf8") as stream:
            stream.write("Extra line\n")
        self.assertIn("changed", self.mcp("memoire_lire", nom="build"))

    def test_no_implicit_promotion_or_secret(self):
        self.mem("add", "Reason", "--desc", "Queue stalled", "--kind", "hypothesis", "--source", "trace")
        for _ in range(2):
            self.mem("add", "Reason", "--desc", "Queue stalled", "--update")
        self.assertIn("hypothesis", self.mem("hook", "codex", "--text"))
        self.mem("add", "Bad", "--desc", "Avoid leak", "--source", "sk-" + "z" * 40, "--force", code=1)
        self.assertFalse((self.memories / "bad.md").exists())
        self.assertNotIn("verified", self.mem("show", "reason").split("---")[0])

    def test_caveat_and_conclusion_survive_long_reply(self):
        self.session("a1223344", "Limits", turns=[("Log", "Hypothesis only. " + "text " * 800 + "No rollout.")])
        reply = self.mem("resume", "--id", "a12233")
        self.assertIn("Hypothesis only", reply)
        self.assertIn("Incomplete excerpt", reply)
        self.assertIn("No rollout", reply)

    def test_legacy_fields_survive_update_and_sync(self):
        self.memories.mkdir()
        p = self.memories / "limit.md"
        p.write_text("---\nname: limit\ncustom:\n  key: kept\nexpires: 2000-01-01\n---\n\nOld\n", encoding="utf8")
        self.mem("add", "Limit", "--desc", "New", "--update")
        self.assertIn("  key: kept", p.read_text(encoding="utf8"))
        d = self.base / "shared"
        d.mkdir()
        for device in ("alpha", "beta"):
            self.use(device)
            self.mem("sync", d, "--project", "demo", "--only", "limit", "--apply")
            self.assertIn("expired", self.mem("show", "limit"))
