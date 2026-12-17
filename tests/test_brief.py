"""Continuity and boundaries of one-session, local-only handovers."""
import json
import os
import time
from test_mem import Sandbox


class Brief(Sandbox):
    def brief(self, *filters, code=0, **env):
        text = self.mem("resume", "--brief", *filters, code=code, **env)
        self.assertLessEqual(len(text), 900)
        return text

    def test_continuity_matrix(self):
        # 2 transcript formats x 3 selectors x 5 cases = 30 independent handovers.
        # Check the actual CLI and require whole facts OR an explicit stop before action.
        for agent in ("claude", "codex"):
            for selector in ("id", "topic", "latest"):
                for case in ("note", "thread", "missing", "long", "uncertain"):
                    with self.subTest(agent=agent, selector=selector, case=case):
                        self.use(agent + "-" + selector + "-" + case)
                        self.session("other001", "Invoices", 3600)
                        self.mem("handoff", "PRIVATE_OTHER", "--id", "other")
                        turns = [("Build the limiter", "Tests passed"), ("Keep 100/min per key", "Next: test on staging")]
                        self.session("main0012", "Build the limiter", 900, turns=turns, agent=agent)
                        if case == "thread":
                            self.mem("thread", "api", "--link", "main", "--goal", "Limiter",
                                     "--decision", "No production", "--blocker", "Small DB",
                                     "--next", "Test 200/min", "--note", "Hypothesis from logs")
                        elif case == "long":
                            self.mem("handoff", "Safe to deploy " + "x" * 1200 + " only on staging", "--id", "main")
                        elif case != "missing":
                            self.mem("handoff", "Small DB. Test 200/min." +
                                     (" Hypothesis from logs." if case == "uncertain" else ""), "--id", "main")
                        args = {"id": ("--id", "main"), "topic": ("limiter",), "latest": ()}[selector]
                        result = self.brief(*args)
                        for item in ("main0012", "limiter", "100/min per key", "staging"):
                            self.assertIn(item, result)
                        self.assertNotIn("PRIVATE_OTHER", result)
                        self.assertNotIn("Answer other001", result)
                        if case in ("long", "missing"):
                            self.assertIn("Details required", result)
                            self.assertNotIn("Safe to deploy", result)
                        else:
                            self.assertLessEqual(len(result), 600)
                            self.assertIn("Small DB", result)
                            self.assertIn("200/min", result)
                            self.assertNotIn("Details required", result)
                        if case in ("thread", "uncertain"):
                            self.assertIn("Hypothesis from logs", result)
                        if case == "thread":
                            self.assertIn("No production", result)

    def test_hook_matches_selected_session_without_regenerating_index(self):
        self.session("sid-one", "Limits", turns=[("100/key", "Caveat: DB too small")])
        self.mem("handoff", "Try 200/min in staging", "--id", "sid")
        index = self.hub / "INDEX.md"
        index.write_text("do not regenerate", encoding="utf8")
        text = self.brief().strip()
        self.assertEqual(index.read_text(encoding="utf8"), "do not regenerate")
        self.assertIn(text, self.mem("hook", "codex", "--text"))
        self.assertEqual(index.read_text(encoding="utf8"), "do not regenerate")
        self.assertEqual(text.count("100/key"), 1)
        self.assertIn("Caveat: DB too small", text)

    def test_excludes_self_and_handles_ambiguous_and_missing_sessions(self):
        self.session("abc-0", "Current", 10)
        self.session("abc-1", "Older", 60)
        self.session("abc-2", "Oldest", 70)
        self.assertIn("Ambiguous", self.brief("--id", "abc-", code=1))
        self.assertNotIn("Answer", self.brief("--id", "abc-", code=1))
        self.assertNotIn("Answer", self.brief("--id", "missing", code=1))
        self.assertNotIn("Answer", self.brief("nomatch", code=1))
        self.assertNotIn("Answer abc-0", self.brief(MEM_SESSION_ID="abc-0"))
        self.assertIn("Other", self.brief(MEM_SESSION_ID="abc-0"))
        self.assertIn("abc-2", self.brief("--all", "--id", "abc-2"))
        self.assertIn("--all --id abc-2", self.brief("--all", "--id", "abc-2"))
        self.mem("resume", "--brief", "--full", code=2)

    def test_offline_thread_and_oversized_decisions(self):
        self.mem("thread", "offline", "--goal", "Plan", "--next", "Sketch")
        text = self.brief("--thread", "offline")
        self.assertIn("Sketch", text)
        self.assertIn("No transcript", text)
        self.mem("thread", "offline", "--decision", "Approved " + "z" * 1000 + " only if green")
        text = self.brief("--thread", "offline")
        self.assertIn("Details required", text)
        self.assertNotIn("Approved", text)
        self.assertIn("only if green", self.mem("resume", "--thread", "offline", "--full"))

    def test_qualified_fields_source_and_clear_are_preserved(self):
        self.session("initial-001", "Draft", 7200)
        self.session("current-002", "Revise", 30, agent="codex")
        self.mem("thread", "review", "--link", "initial", "--decision", "Unverified. Check cache")
        self.mem("thread", "review", "--link", "current", "--decision", "Only staging", "--blocker", "Wait")
        self.mem("thread", "review", "--blocker", "-", "--next", "Read logs")
        text = self.brief("--thread", "review")
        for marker in ("Unverified. Check cache", "Only staging", "Read logs", "initial-001", "current-002"):
            self.assertIn(marker, text)
        self.assertNotIn("Wait", text)
        self.assertIn("Unverified. Check cache", self.mem("hook", "codex", "--text"))

    def test_protect_whole_messages_and_redact_before_output(self):
        secret = "sk-" + "a" * 60
        self.session("sid", "Title", turns=[("Use " + secret, "Hypothesis " + "x" * 850 + " deploy now")])
        self.mem("handoff", "Continue with care", "--id", "sid")
        for output in (self.brief(), self.mem("hook", "claude", "--text")):
            self.assertNotIn(secret, output)
            self.assertIn("[hidden]", output)
            self.assertIn("Details required", output)
            self.assertNotIn("deploy now", output)
            self.assertNotIn("Hypothesis", output)
        self.assertIn("Détail requis", self.brief(MEM_LANG="fr"))

    def test_large_transcripts_keep_the_first_constraint_and_last_request(self):
        for agent in ("claude", "codex"):
            self.use(agent)
            path = self.session("long001", "Long", agent=agent,
                                turns=[("Local files only", "First"), ("Verify again", "No network")])
            lines = path.read_bytes().splitlines(keepends=True)
            lines.insert(3 if agent == "codex" else 2,
                         (json.dumps({"type": "progress", "details": "z" * 3000}) + "\n").encode() * 1000)
            path.write_bytes(b"".join(lines))
            os.utime(path, (time.time() - 60,) * 2)
            text = self.brief("--id", "long")
            for marker in ("Local files only", "Verify again", "No network", "Details required"):
                self.assertIn(marker, text)

    def test_mcp_local_only_and_strict_id(self):
        self.session("sid-0123", "Draft", turns=[("Please draft", "Recheck assumption")])
        def call(params, local=True):
            data = {"jsonrpc": "2.0", "id": 1, "method": "tools/call",
                    "params": {"name": "memoire_reprise", "arguments": params}}
            cmd = ["mcp", "--reprise"] if local else ["mcp"]
            return json.loads(self.mem(*cmd, inp=json.dumps(data) + "\n", GEMINI_PROJECT_DIR=str(self.project)))["result"]
        params = {"brief": True, "id": "sid-0123"}
        self.assertTrue(call(params, False)["isError"])
        response = call(params)
        self.assertFalse(response["isError"])
        self.assertEqual(response["content"][0]["text"], self.brief("--id", "sid-0123").strip())
        for bad in (dict(params, id="../../"), dict(params, detail=True), dict(params, brief="true")):
            self.assertTrue(call(bad)["isError"])

    def test_current_note_prior_user_constraints_and_stale_handoff(self):
        path = self.session("testing", "Test", turns=[
            ("Test the import", "OK"), ("Staging only", "Noted"), ("Continue", "Dry run")])
        self.mem("handoff", "Test data import", "--id", "testing")
        text = self.brief()
        self.assertIn("Staging only", text)
        self.assertNotIn("Details required", text)
        os.utime(path, (time.time() + 180,) * 2)
        self.assertIn("Details required", self.brief())

    def test_generated_guidance_is_bilingual_and_idempotent(self):
        rules = self.home / ".claude/CLAUDE.md"
        rules.write_text("Existing guidance\n", encoding="utf8")
        (self.home / ".agents/skills").mkdir(parents=True, exist_ok=True)
        for lang in ("en", "fr", "fr"):
            self.mem("install", "--no-hooks", "--lang", lang, MEM_PORT="0", MEM_LANG=lang)
            content = rules.read_text(encoding="utf8")
            self.assertIn("Existing guidance", content)
            for text in (content, (self.home / ".agents/skills/memoire-partagee/SKILL.md").read_text(encoding="utf8")):
                self.assertEqual(text.count("mem resume --brief"), 1)
                self.assertEqual(text.count("mem check "), 1)
                self.assertIn("--kind hypothesis", text)
                self.assertIn("--state verified --source", text)
                self.assertNotIn("{RESUME}", text)
                self.assertIn("Détail requis" if lang == "fr" else "Details required", text)
