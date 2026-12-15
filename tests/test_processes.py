"""Synthetic process tables only. Tests never inspect the developer's sessions."""
import datetime
import io
import os
from pathlib import Path
import subprocess
import sys
import unittest
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "bin"))
from memlib import processes as p

WHEN = "Tue Dec 15 13:04:17 2026"
STAMP = int(datetime.datetime(2026, 12, 15, 13, 4, 17, tzinfo=datetime.timezone.utc).timestamp())


def row(pid, ppid, comm, start=STAMP):
    name, agent = p._identity(comm)
    return dict(pid=pid, ppid=ppid, start=start, name=name, agent=agent, rss=8192, cpu=0.2)


class Sampling(unittest.TestCase):
    def test_unsupported_does_not_run_commands(self):
        with mock.patch.object(sys, "platform", "win32"), mock.patch.object(p, "_ps") as ps:
            self.assertFalse(p.supported())
            self.assertEqual(p.snapshot(), [])
            ps.assert_not_called()

    def test_sanitized_sample_and_wrapper_race(self):
        data = [
            f" 10 1 {WHEN} 1.0 8192 /a private path/app",
            f" 11 1 {WHEN} 0.0 1 /usr/bin/node",
            f" 12 1 {WHEN} 108.3 128 /Users/private/.local/share/claude/versions/2.1.346",
            f" 13 1 {WHEN} 8.5 55 /usr/bin/node",
            f" 14 1 {WHEN} 0.0 3 /usr/bin/python3.12",
            f" 15 1 {WHEN} 0.0 800 /Applications/Orca Agents.app/Contents/MacOS/Orca Agents",
            f" 16 1 {WHEN} 0.0 500 /usr/bin/node",
            f" 17 1 {WHEN} 0.0 33 npm exec tsx mcp/server.ts --token hidden",
            f" 18 1 {WHEN} nan 123 ignored", "malformed",
        ]
        args = [f" 11 501 {WHEN} node /a/node_modules/@openai/codex/bin/codex.js --token hidden",
                f" 13 501 {WHEN.replace('13:04', '13:05')} node /bin/claude",
                f" 14 502 {WHEN} python -m hermes_cli gateway",
                f" 16 501 {WHEN} node app.js /bin/claude",
                f" 21 501 {WHEN} node /bin/claude"]
        with mock.patch.object(sys, "platform", "darwin"), \
             mock.patch.object(os, "getuid", return_value=501, create=True), \
             mock.patch.object(p, "_ps", side_effect=[data, args]) as ps:
            rows = p.snapshot(timeout=0.5)
        self.assertEqual([c.kwargs["timeout"] for c in ps.call_args_list], [0.5, 0.5])
        self.assertEqual(len(rows), 8)
        self.assertEqual(rows[2], dict(pid=12, ppid=1, start=STAMP, name="claude",
                                       agent="claude", cpu=108.3, rss=128*1024))
        self.assertEqual([r["agent"] for r in rows], ["", "codex", "claude", "", "", "orca", "", ""])
        self.assertEqual(rows[-1]["name"], "MCP")
        self.assertEqual(ps.call_args_list[0].args[0], ["-U", "501"])
        self.assertEqual(ps.call_args_list[1].args[0], ["-p", "11,13,14,16"])
        for forbidden in ("private", "hidden", "token", "app.js", "/bin"):
            self.assertNotIn(forbidden, repr(rows))

    def test_no_argument_leak_into_subprocess_environment(self):
        with mock.patch.object(subprocess, "run", return_value=subprocess.CompletedProcess([], 0, "")) as run, \
             mock.patch.dict(os.environ, {"MEM_TOKEN": "hidden"}):
            p._ps(["-U", "1"], "pid=,comm=")
        env = run.call_args.kwargs["env"]
        self.assertEqual(env["TZ"], "UTC")
        self.assertEqual(env["LC_ALL"], "C")
        self.assertNotIn("MEM_TOKEN", env)

    def test_linux_cpu_uses_elapsed_ticks_and_kernel_birth(self):
        def stat(utime, stime, birth):
            # Deliberately ambiguous comm and high cutime/cstime values.
            return io.BytesIO((f"10 (x ) test) S " + "0 " * 10 +
                               f"{utime} {stime} 999 999 0 0 1 0 {birth} 0").encode())

        samples = [stat(10, 20, 900), stat(260, 70, 900), stat(500, 70, 901),
                   PermissionError(), io.BytesIO(b"bad")]
        lines = [f" 10 1 {WHEN} 2.1 133 agy", f" 11 1 {WHEN} 3.0 300 unrelated"]
        with mock.patch.object(sys, "platform", "linux"), \
             mock.patch.object(os, "getuid", return_value=501, create=True), \
             mock.patch.object(os, "sysconf", return_value=100, create=True), \
             mock.patch.object(p, "_ps", return_value=lines), \
             mock.patch.object(p, "_linux_previous", {}), \
             mock.patch.object(p.time, "monotonic", side_effect=[10, 12, 14, 16, 18]), \
             mock.patch("builtins.open", side_effect=samples) as reader:
            self.assertEqual([p.snapshot()[0]["cpu"] for _ in samples], [2.1, 150.0, 2.1, 2.1, 2.1])
            self.assertEqual(reader.call_args_list, [mock.call("/proc/10/stat", "rb")] * len(samples))
            self.assertEqual(p._linux_previous, {})

    def test_entry_points(self):
        for name, command, expected in [
            ("node", "node /usr/bin/gemini", ("node", "gemini")),
            ("node", "node /a/node_modules/@anthropic-ai/claude-code/cli.js", ("node", "claude")),
            ("node", "node /a/node_modules/openclaw/dist/index.js gateway", ("openclaw-gateway", "openclaw")),
            ("python", "python -m hermes_cli gateway", ("hermes-gateway", "hermes")),
            ("codex", "codex app-server", ("codex app-server", "codex")),
            ("codex", "codex --no-daemon", None),
            ("node", "node /a/mcp/tool.js", ("MCP", "")),
            ("node", "node /a/node_modules/@wonderwhy-er/desktop-commander/index.js", ("MCP", "")),
            ("node", "node /bin/codex app-server", ("codex app-server", "codex")),
            ("node", "node /bin/openclaw chat gateway", ("node", "openclaw")),
            ("python", "python -c 'print(claude)'", None),
        ]:
            with self.subTest(name=name, command=command):
                self.assertEqual(p._launcher(name, command), expected)


class Attribution(unittest.TestCase):
    def test_nested_sessions_shared_hosts_and_tools(self):
        rows = [row(2, 1, "Orca Agents"), row(3, 2, "orca-terminal-host"), row(4, 3, "zsh"),
                row(5, 4, "codex"), row(6, 5, "codedb"), row(7, 5, "node_repl"),
                row(8, 5, "claude"), row(9, 8, "node"), row(10, 4, "agy"),
                row(11, 1, "codedb"), row(12, 11, "python3"), row(13, 1, "node"),
                row(14, 5, "llama-server"), row(15, 1, "OrbStack Helper"),
                row(16, 1, "Claude"), row(17, 16, "claude"), row(18, 1, "other")]
        groups = {g["pid"]: g for g in p.groups(reversed(rows))}
        self.assertEqual(set(groups), {2, 5, 8, 10, 11, 14, 15, 16, 17})
        self.assertEqual([q["pid"] for q in groups[5]["processes"]], [5, 6, 7])
        self.assertEqual(groups[5]["cpu"], 0.6)
        self.assertEqual(groups[5]["rss"], 3 * 8192)
        self.assertEqual(groups[8]["kind"], "agent")
        self.assertEqual(groups[10]["agent"], "agy")
        self.assertEqual(groups[11]["kind"], "unassigned")
        for pid in (2, 14, 15, 16):
            self.assertEqual(groups[pid]["kind"], "shared")
        all_pids = [q["pid"] for g in groups.values() for q in g["processes"]]
        self.assertCountEqual(all_pids, set(range(2, 18)) - {13})

    def test_wrapper_and_distinct_nested_agent(self):
        wrapper = dict(row(20, 1, "node"), agent="codex")
        groups = p.groups([row(21, 20, "codex"), wrapper, row(22, 21, "codex")])
        self.assertEqual([[q["pid"] for q in g["processes"]] for g in groups], [[20, 21], [22]])

    def test_reused_parent_and_cyclic_graph(self):
        rows = [row(2, 1, "grok", start=STAMP+1), row(3, 2, "codedb"),
                row(4, 5, "zsh"), row(5, 4, "bash")]
        groups = p.groups(rows)
        self.assertEqual([(g["pid"], g["kind"]) for g in groups], [(2, "agent"), (3, "unassigned")])
        self.assertEqual(p.groups([]), [])


if __name__ == "__main__":
    unittest.main()
