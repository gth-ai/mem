"""Local CLI tests. Each test owns its HOME, project, settings and transcripts."""
import json
import os
from pathlib import Path
import re
import subprocess
import sys
import tempfile
import time
import unittest
from unittest.mock import patch

CLI = Path(__file__).resolve().parents[1] / "bin" / "mem"


class Sandbox(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.base = Path(temp.name).resolve()
        self.use("alpha")

    def use(self, device):
        self.home = self.base / device
        self.project = self.home / "project"
        self.project.mkdir(parents=True, exist_ok=True)
        self.store = self.home / ".claude/projects" / re.sub("[^a-zA-Z0-9]", "-", str(self.project))
        self.store.mkdir(parents=True, exist_ok=True)
        self.hub = self.home / ".agents/memory"
        self.memories = self.store / "memory"

    def mem(self, *args, code=0, inp="", **env):
        e = {k: v for k, v in os.environ.items() if not k.startswith(("MEM_", "CLAUDE_", "CODEX_"))}
        e.update(HOME=str(self.home), USERPROFILE=str(self.home), MEM_HUB=str(self.hub),
                 MEM_LANG="en", MEM_NO_UI="1", MEM_AGENT="test", PYTHONUTF8="1")
        e.update(env)
        # MEM_NO_UI suppresses hook startup, but install can restart an existing hub.
        e["MEM_PORT"] = "0"
        r = subprocess.run([sys.executable, str(CLI), *map(str, args)], input=inp, cwd=self.project,
                           capture_output=True, env=e, encoding="utf8", timeout=45)
        self.assertEqual(r.returncode, code, (args, r.stdout, r.stderr))
        return r.stdout + r.stderr

    def session(self, sid, title, age=1200, turns=None, agent="claude"):
        path = self.store / (sid + ".jsonl")
        rows = []
        if agent == "codex":
            path = self.home / ".codex/sessions" / ("rollout-" + sid + ".jsonl")
            path.parent.mkdir(parents=True, exist_ok=True)
            rows.append(dict(type="session_meta", payload=dict(id=sid, cwd=str(self.project),
                        thread_source="user", source="cli")))
        for ask, answer in (turns or [(title, "Answer " + sid)]):
            for role, text in (("user", ask), ("assistant", answer)):
                if agent == "codex":
                    rows.append(dict(type="response_item", payload=dict(type="message", role=role,
                                content=[dict(type="input_text" if role == "user" else "output_text", text=text)])))
                else:
                    rows.append(dict(type=role, cwd=str(self.project), sessionId=sid,
                                message=dict(content=[dict(type="text", text=text)])))
        if agent == "claude":
            rows.append(dict(type="ai-title", aiTitle=title))
        path.write_text("".join(json.dumps(r, separators=(",", ":"))+"\n" for r in rows), encoding="utf8")
        os.utime(path, (time.time() - age,) * 2)
        return path


class Reliability(Sandbox):
    def test_sandbox_install_never_targets_the_desktop_hub(self):
        # Inspect the launch without actually contacting a running hub on regression.
        with patch.dict(os.environ, MEM_PORT="7717"), patch.object(subprocess, "run") as run:
            run.return_value = subprocess.CompletedProcess([], 0, "", "")
            self.mem("install", "--no-hooks")
        self.assertEqual(run.call_args.kwargs["env"].get("MEM_PORT"), "0")

    def test_id_survives_age_and_volume(self):
        self.session("aaaaaa01", "Budget", 70 * 86400)
        for i in range(46):
            self.session("bbb%05d" % i, "News", 50 + i)
        self.assertIn("Answer aaaaaa01", self.mem("resume", "--id", "aaaaaa01"))
        self.assertNotIn("Answer aaaaaa01", self.mem("resume", "--id", "aaaaaa01", "--days", "1", code=1))
        self.assertIn("Ambiguous", self.mem("resume", "--id", "bbb", code=1))

    def test_handoff_isolation(self):
        self.session("a1111111", "Budget", 100)
        self.session("b2222222", "Design", 300)
        self.mem("handoff", "Review mobile mockup", MEM_SESSION_ID="b2222222")
        self.assertIn("Review mobile mockup", self.mem("resume", "--id", "b222"))
        for args in [("resume", "--id", "a111"), ("resume",), ("context",), ("hook", "codex", "--text")]:
            self.assertNotIn("Review mobile mockup", self.mem(*args))
        self.mem("handoff", "Note from budget", "--id", "a111")
        self.assertNotIn("Note from budget", self.mem("resume", "--id", "b222"))
        self.assertIn("Note from budget", self.mem("resume", "--id", "a111"))

    def test_full(self):
        self.session("abcd", "Plan", turns=[("Ask %d" % i, "Reply %d" % i) for i in range(20)])
        text = self.mem("resume", "--id", "abcd", "--full")
        for i in range(20):
            self.assertIn("Ask %d" % i, text)
            self.assertIn("Reply %d" % i, text)

    def test_update_index(self):
        self.mem("add", "Some Title", "--desc", "First")
        index = self.memories / "MEMORY.md"
        index.write_text("# Keep\n" + index.read_text(encoding="utf8"), encoding="utf8")
        self.mem("add", "Title", "--name", "some-title", "--desc", "Updated", "--update")
        txt = index.read_text(encoding="utf8")
        self.assertIn("# Keep", txt)
        self.assertEqual(txt.count("some-title.md"), 1)
        self.assertIn("[Title](some-title.md): Updated", txt)
        self.assertNotIn("First", txt)


class Work(Sandbox):
    def test_cross_agent_thread_and_source(self):
        self.session("cc111111", "Begin the app", 400)
        self.session("dd222222", "Continue the app", 300, agent="codex")
        self.session("ee333333", "Something else", 100)
        self.mem("thread", "app", "--link", "cc11", "--goal", "Ship app", "--decision", "Keep Python")
        self.mem("handoff", "--thread", "app", "--id", "dd22", "--done", "Tested",
                 "--files", "app.py", "--next", "CI checks", "--status", "waiting")
        text = self.mem("resume", "--thread", "app")
        for expected in ("Ship app", "Keep Python", "cc111111", "dd222222", "Waiting", "CI checks", "app.py", "Tested"):
            self.assertIn(expected, text)
        self.assertNotIn("Answer ee333333", text)
        self.assertIn("Keep Python", self.mem("resume", "--id", "dd22"))
        self.assertIn("Keep Python", self.mem("resume", "--all", "--id", "dd22"))
        self.assertNotIn("Keep Python", self.mem("resume", "--id", "ee33"))
        self.mem("thread", "another", "--link", "cc11", code=1)
        self.mem("thread", "app", "--status", "done", "--next", "-")
        self.assertNotIn("CI checks", self.mem("resume", "--thread", "app"))
        self.assertIn("Done", self.mem("thread"))
        self.mem("thread", "app", "--goal", "sk-" + "z" * 25, code=1)

    def test_resume_without_transcript(self):
        self.mem("thread", "offline", "--goal", "Record an idea", "--next", "Sketch")
        self.assertIn("Sketch", self.mem("resume", "--thread", "offline"))
        self.mem("resume", "--thread", "missing", code=1)


class Retrieval(Sandbox):
    def test_concepts_and_joint_results(self):
        self.session("aaa11111", "Mémoires Markdown partagées entre agents", 400,
                     [("Créons un outil pour créer mem, passer de Claude vers Codex", "Answer aaa11111")])
        self.session("bbb22222", "Other", 100)
        self.mem("add", "mem", "--desc", "Créer une mémoire commune")
        for q in ["création de mem", "mémoire partagée", "projet pour passer de Claude à Codex", "shared memories"]:
            self.assertIn("Answer aaa11111", self.mem("resume", q))
        text = self.mem("search", "création de mem", "--sessions", "--here")
        self.assertIn("aaa11111", text)
        self.assertIn("mem.md", text)
        self.assertNotIn("Answer", text)
        self.mem("search", "shared memories", "--exact", code=1)
        self.mem("search", "typhoon", code=1)

    def test_local_vectors_and_custom_aliases(self):
        self.mem("add", "Catalog", "--desc", "aubergine")
        vec = self.home / "local.vec"
        vec.write_text("3 2\neggplant 1 0\naubergine 0.99 0.01\npiano 0 1\n", encoding="utf8")
        (self.hub / "config.json").write_text(json.dumps(dict(vectors=str(vec), synonyms=["catalog listings"])),encoding="utf8")
        self.assertIn("catalog.md", self.mem("search", "eggplant"))
        self.assertIn("catalog.md", self.mem("search", "listings"))
        self.mem("search", "piano", code=1)


class Maintenance(Sandbox):
    def test_history_diff_restore(self):
        self.mem("add", "Rule", "--desc", "One")
        self.mem("add", "Rule", "--desc", "Two", "--update")
        versions = json.loads(self.mem("history", "rule", "--json"))
        self.assertEqual(len(versions), 2)
        old = versions[-1]["id"]
        diff = self.mem("history", "rule", "--diff", old)
        self.assertIn("-One", diff)
        self.assertIn("+Two", diff)
        self.mem("restore", "rule", old)
        self.assertIn("Two", self.mem("show", "rule"))
        self.mem("restore", "rule", old, "--yes")
        self.assertIn("One", self.mem("show", "rule"))
        self.assertIn("One", (self.memories / "MEMORY.md").read_text(encoding="utf8"))
        self.assertEqual(len(json.loads(self.mem("history", "rule", "--json"))), 3)
        self.mem("restore", "rule", "../wrong", "--yes", code=1)
        self.mem("add", "Bad", "--name", "../bad", "--desc", "no", code=1)

    def test_read_only_review(self):
        self.mem("add", "A", "--desc", "Runtime: Python\n[[missing]]")
        self.mem("add", "B", "--desc", "Runtime: Rust")
        self.mem("add", "C", "--desc", "Runtime: Rust")
        os.utime(self.memories / "a.md", (time.time() - 200 * 86400,) * 2)
        results = json.loads(self.mem("audit", "--json", "--here"))
        self.assertEqual({r["kind"] for r in results}, {"conflict", "broken", "duplicate", "stale"})
        self.assertIn("Rust", self.mem("show", "b"))


class Sync(Sandbox):
    def setUp(self):
        super().setUp()
        self.shared = self.base / "exchange"
        self.shared.mkdir()

    def sync(self, *args, code=0):
        return self.mem("sync", self.shared, "--project", "demo", "--only", "rule", *args, code=code)

    def change(self, text):
        self.mem("add", "Rule", "--desc", text, "--update")

    def test_preview_roundtrip_and_conflicts(self):
        self.change("v1")
        self.mem("add", "Private", "--desc", "Not selected")
        self.assertIn("push", self.sync())
        self.assertFalse(list(self.shared.iterdir()))
        self.sync("--apply")
        self.use("beta")
        self.assertIn("pull", self.sync("--apply"))
        self.assertIn("v1", self.mem("show", "rule"))
        self.assertFalse((self.memories / "private.md").exists())
        self.change("v2")
        self.sync("--apply")
        self.use("alpha")
        self.sync("--apply")
        self.assertIn("v2", self.mem("show", "rule"))
        self.change("v3 alpha")
        self.use("beta")
        self.change("v3 beta")
        self.sync("--apply")
        self.use("alpha")
        self.assertIn("conflict", self.sync("--apply", code=2))
        self.assertIn("v3 alpha", self.mem("show", "rule"))
        self.sync("--resolve", "local", "--apply")
        self.use("beta")
        self.sync("--apply")
        self.assertIn("v3 alpha", self.mem("show", "rule"))
        self.assertIn("same", self.sync())
        self.assertGreaterEqual(len(json.loads(self.mem("history", "rule", "--json"))), 4)

    def test_named_checkpoints_without_transcripts(self):
        self.session("cc000001", "Build", turns=[("Create app","private-answer")])
        self.mem("thread", "app", "--goal", "Deliver", "--link", "cc000001", "--next", "QA")
        args = ["sync", self.shared, "--project", "demo", "--thread", "app", "--apply"]
        self.mem(*args)
        payload = next(self.shared.rglob("*.json")).read_text(encoding="utf8")
        self.assertNotIn("private-answer", payload)
        self.assertNotIn(str(self.project), payload)
        self.use("beta")
        self.mem(*args)
        self.assertIn("Deliver", self.mem("resume", "--thread", "app"))

    def test_invalid_items(self):
        self.mem("add", "Rule", "--desc", "sk-" + "a" * 25, "--force")
        self.sync("--apply", code=1)
        self.assertFalse(list(self.shared.iterdir()))
        self.change("clean")
        self.sync("--apply")
        f = next(self.shared.rglob("*.json"))
        f.write_text(f.read_text(encoding="utf8").replace("clean", "corrupt"), encoding="utf8")
        self.use("beta")
        self.sync("--apply", code=1)
        self.assertFalse((self.memories / "rule.md").exists())
        self.mem("sync", self.shared, "--project", "../bad", "--only", "rule", code=1)

    def test_offline_concurrent_revisions(self):
        import shutil
        self.change("Start")
        self.sync("--apply")
        original = self.shared
        self.shared = self.base / "beta-share"
        shutil.copytree(original, self.shared)
        self.use("beta")
        self.sync("--apply")
        self.change("Beta change")
        self.sync("--apply")
        self.use("alpha")
        mirror, self.shared = self.shared, original
        self.change("Alpha change")
        self.sync("--apply")
        shutil.copytree(mirror, original, dirs_exist_ok=True)
        self.assertIn("conflict", self.sync("--apply", code=2))
        self.sync("--resolve", "local", "--apply")
        self.use("beta")
        shutil.copytree(original, mirror, dirs_exist_ok=True)
        self.shared = mirror
        self.sync("--apply")
        self.assertIn("Alpha change", self.mem("show", "rule"))
        self.assertEqual(len(list(mirror.rglob("*.json"))), 4)


class Integration(Sandbox):
    def test_hook_checkpoint_and_mcp_boundary(self):
        self.session("old12345", "Translate text")
        self.mem("thread", "demo", "--link", "old1", "--next", "Proofread")
        self.assertIn("Proofread", self.mem("hook", "codex", "--text"))
        self.mem("add", "Public", "--desc", "Translate")
        payload = json.dumps({"jsonrpc":"2.0","id":1,"method":"tools/call",
             "params":{"name":"memoire_chercher","arguments":{"mots":"Translate","sessions":True}}}) + "\n"
        res = self.mem("mcp", inp=payload)
        self.assertIn("public.md", res)
        self.assertNotIn("old12345", res)
        payload = json.dumps({"jsonrpc":"2.0","id":2,"method":"tools/call",
             "params":{"name":"memoire_reprise","arguments":{"thread":"demo"}}}) + "\n"
        self.assertIn("Proofread", self.mem("mcp", "--reprise", inp=payload))

    def test_foreign_config_and_legacy_handoff(self):
        self.mem("handoff", "Old project note")
        self.session("aaaaa001", "Prototype")
        self.session("bbbbb002", "Roadmap")
        self.assertNotIn("Old project note", self.mem("resume", "--id", "aaaa"))
        self.assertNotIn("Old project note", self.mem("resume"))
        self.assertIn("Old project note", self.mem("handoff"))
        self.assertNotIn("Old project note", self.mem("hook", "codex", "--text"))

    def test_automatic_summary_and_parallel_writes(self):
        text = "Decision: JSON\nNext step: verify the build\nFiles: build.py"
        self.session("abc00001", "Delivery", turns=[("Deliver the app", text), ("Continue", "Okay")])
        self.assertIn("verify the build", self.mem("resume"))
        from concurrent.futures import ThreadPoolExecutor
        def save(i):
            self.mem("add", "test-%d" % i, "--desc", "ok")
        with ThreadPoolExecutor(max_workers=4) as pool:
            list(pool.map(save, range(8)))
        self.assertEqual((self.memories/"MEMORY.md").read_text(encoding="utf8").count("](test-"),8)
