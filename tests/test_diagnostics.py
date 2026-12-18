"""Configuration checks run against a temporary home and a disposable copy of mem."""
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
import tempfile
import unittest


REPO = Path(__file__).resolve().parents[1]
# Watch attempts as well as final state. A temporary write followed by cleanup
# or a caught exception must also fail these tests.
GUARD = """
import os, sys
def watch(event, args):
    if event == "open":
        name, _, flags = args
        if flags & (os.O_CREAT | os.O_TRUNC | os.O_RDWR | os.O_WRONLY):
            os._exit(80)
        if isinstance(name, str) and name.endswith(("jsonl", "paths.json", "codex_meta.json", ".sqlite")):
            os._exit(81)
    if event in ("os.mkdir", "os.remove", "os.rename", "os.chmod", "os.symlink",
                 "socket.connect", "subprocess.Popen", "sqlite3.connect"):
        os._exit(82)
sys.addaudithook(watch)
sys.argv.pop(0)
with open(sys.argv[0], "rb") as stream:
    program = compile(stream.read(), sys.argv[0], "exec")
# Disable -B after interpreter startup to test mem's bytecode guard itself.
sys.dont_write_bytecode = False
exec(program, dict(__name__="__main__", __file__=sys.argv[0]))
"""


class Diagnostics(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.base = Path(temp.name).resolve()
        self.home = self.base / "private-marker"
        self.home.mkdir()
        self.cli = self.base / "copy/bin/mem"
        shutil.copytree(REPO / "bin", self.cli.parent, ignore=shutil.ignore_patterns("__pycache__"))
        shutil.copytree(REPO / "ui", self.cli.parents[1] / "ui")
        self.env = {k: v for k, v in os.environ.items()
                    if not k.startswith(("MEM_", "CODEX_", "CLAUDE_", "PYTHON"))}
        self.env.update(HOME=str(self.home), USERPROFILE=str(self.home),
                        MEM_LANG="en", MEM_NO_UI="1", MEM_PORT="0", PYTHONUTF8="1")
        self.hub = self.home / ".agents/memory"
        self.claude = self.home / ".claude/CLAUDE.md"
        self.codex = self.home / ".codex/hooks.json"
        self.orca = self.home / "Library/Application Support/orca/codex-accounts/private-marker/home/hooks.json"

    def write(self, path, text):
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf8")

    def run_cli(self, *args, code=0, guard=True):
        cmd = [sys.executable, "-B"] + (["-c", GUARD] if guard else []) + [str(self.cli), *args]
        result = subprocess.run(cmd, cwd=self.home, env=self.env, capture_output=True, timeout=30, encoding="utf8")
        self.assertEqual(result.returncode, code, (args, result.stderr, result.stdout))
        if guard:
            self.assertNotIn("private-marker", result.stdout + result.stderr)
            self.assertNotIn("secret-marker", result.stdout + result.stderr)
            self.assertFalse(list(self.cli.parent.rglob("*.pyc")))
        return result.stdout

    def report(self, *args, code=0):
        report = json.loads(self.run_cli(*args, "--json", code=code))
        self.assertTrue(report["read_only"])
        self.assertEqual(report["ok"], code == 0)
        return {item["component"]: item for item in report["checks"]}

    def test_windows_launchers_preserve_exact_line_endings_on_reinstall(self):
        # Also exercise both launchers on Unix in a separate disposable home.
        code = """
import runpy, sys, os
ns = runpy.run_path(sys.argv[1])
install = ns["install_win_shims"]
install.__globals__["MEM_BIN"] = os.path.join(os.getcwd(), "bin", "mem.cmd")
install()
"""
        cmd = [sys.executable, "-B", "-c", code, str(self.cli)]
        subprocess.run(cmd, cwd=self.home, env=self.env, check=True, timeout=30)
        batch = self.home / "bin/mem.cmd"
        shell = self.home / "bin/mem"
        self.assertTrue(batch.read_bytes().endswith(b"%*\r\n"))
        self.assertEqual(batch.read_bytes().count(b"\r"), 1)
        self.assertTrue(shell.read_bytes().startswith(b"#!/bin/sh\n"))
        self.assertNotIn(b"\r", shell.read_bytes())
        for launcher in (shell, batch):
            os.utime(launcher, (1000000000, 1000000000))
        subprocess.run(cmd, cwd=self.home, env=self.env, check=True, timeout=30)
        self.assertEqual([f.stat().st_mtime for f in (shell, batch)], [1000000000] * 2)

    def test_empty_home(self):
        self.run_cli("doctor", "--read-only", code=1)
        self.report("doctor", code=1)
        self.report("doctor", "--instructions")
        self.run_cli("install", "--json", code=2)
        self.run_cli("install", "--dry-run", "--lang", "fr", "--name", "secret-marker")
        self.assertEqual(list(self.home.iterdir()), [])

    def test_install_preview_and_drift(self):
        self.write(self.claude, "# Existing secret-marker\n")
        self.write(self.codex, "{}")
        self.write(self.home / ".codex/sessions/rollout-1.jsonl", "secret-marker")
        self.write(self.home / ".claude/projects/local/memory/test.md", "secret-marker")
        self.write(self.home / ".agents/skills/other/SKILL.md", "secret-marker")
        plan = self.report("install", "--dry-run", "--hooks", "codex")
        self.assertEqual(plan["Claude Code / block"]["action"], "update")
        self.assertEqual(plan["Claude Code / hook"]["status"], "skipped")
        self.assertEqual(plan["Codex / hook"]["action"], "update")
        self.assertEqual(plan["memoire-partagee / skill"]["action"], "create")
        self.assertFalse(self.hub.exists())
        self.run_cli("install", "--hooks", "codex", guard=False)
        self.assertIn("secret-marker", self.claude.read_text(encoding="utf8"))
        self.assertFalse((self.home / ".claude/settings.json").exists())
        self.assertEqual(self.report("doctor")["Codex / hook"]["status"], "ok")
        self.assertEqual(self.report("install", "--dry-run")["Claude Code / block"]["status"], "ok")
        self.assertEqual(self.report("install", "--dry-run", "--no-hooks")["Codex / hook"]["status"], "skipped")
        self.assertEqual(self.report("install", "--dry-run", "--lang", "fr")["Claude Code / block"]["action"], "update")
        current = self.claude.read_text(encoding="utf8")
        for bad, status in [(current * 2, "duplicate"),
                            (current.split("<!-- memoire-partagee:end")[0], "malformed"),
                            (re.sub("begin v[0-9]+", "begin v0", current), "outdated"),
                            (current.replace("<!-- memoire-partagee:end", "extra\n<!-- memoire-partagee:end"), "changed")]:
            with self.subTest(status=status):
                self.write(self.claude, bad)
                checks = self.report("doctor", "--instructions", code=1)
                self.assertEqual(checks["Claude Code / block"]["status"], status)

    def test_overlap_is_advisory_but_multiple_commands_are_an_error(self):
        self.write(self.codex, "{}")
        self.write(self.orca, "{}")
        self.run_cli("install", guard=False)
        rows = self.report("doctor", "--instructions")
        self.assertEqual(rows["Codex / SessionStart"]["status"], "overlap")
        self.assertEqual(rows["Codex / SessionStart"]["severity"], "warning")
        settings = json.loads(self.codex.read_text(encoding="utf8"))
        groups = settings["hooks"]["SessionStart"]
        groups[0]["matcher"] = "resume"
        self.write(self.codex, json.dumps(settings))
        narrow = self.report("doctor", "--instructions")["Codex / hook"]
        self.assertEqual((narrow["status"], narrow["severity"]), ("matcher", "warning"))
        del groups[0]["matcher"]
        groups.append(groups[0])
        self.write(self.codex, json.dumps(settings))
        self.assertEqual(self.report("doctor", code=1)["Codex / hook"]["status"], "duplicate")
        self.write(self.codex, json.dumps({"note": groups[0]["hooks"][0]["command"]}))
        self.assertEqual(self.report("doctor", code=1)["Codex / hook"]["status"], "conflict")
        self.write(self.codex, '{"secret-marker":')
        self.assertEqual(self.report("doctor", code=1)["Codex / hook"]["status"], "unreadable")
        self.write(self.codex, '{"hooks": {"SessionStart": [null]}}')
        self.assertEqual(self.report("doctor", code=1)["Codex / hook"]["status"], "unreadable")

    def test_existing_skill_and_independent_profile(self):
        skill = self.home / ".agents/skills/memoire-partagee/SKILL.md"
        self.write(skill, "old secret-marker")
        self.write(self.codex, "{}")
        plan = self.report("install", "--dry-run")
        self.assertEqual(plan["memoire-partagee / skill"]["status"], "changed")
        self.assertEqual(plan["memoire-partagee / skill"]["action"], "update")
        self.run_cli("install", guard=False)
        self.env["CODEX_HOME"] = str(self.home / "custom")
        self.write(self.home / "custom/hooks.json", self.codex.read_text(encoding="utf8"))
        rows = self.report("doctor", "--instructions")
        self.assertEqual(rows["Codex / SessionStart"]["sources"], 2)
        self.assertEqual(rows["memoire-partagee / skill"]["status"], "ok")
        self.assertNotIn("Codex (CODEX_HOME) / hook", self.report("install", "--dry-run"))

    @unittest.skipIf(os.name == "nt", "Windows installs shims instead of a symlink")
    def test_relative_links_are_resolved_without_replacement(self):
        self.write(self.codex, "{}")
        self.run_cli("install", guard=False)
        link = self.home / ".local/bin/mem"
        link.unlink()
        target = os.path.relpath(self.cli, link.parent)
        link.symlink_to(target)
        self.orca.parent.mkdir(parents=True)
        self.orca.symlink_to(os.path.relpath(self.codex, self.orca.parent))
        checks = self.report("doctor")
        self.assertEqual(checks["mem"]["status"], "ok")
        self.assertNotIn("Codex / SessionStart", checks)
        self.assertEqual(self.report("install", "--dry-run")["mem"]["status"], "ok")
        self.assertEqual(os.readlink(link), target)
        self.assertTrue(self.orca.is_symlink())
