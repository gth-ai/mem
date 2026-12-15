"""Live monitoring uses synthetic clocks/processes. Never signal a real program."""
from contextlib import redirect_stdout
from io import StringIO
import json
import os
from pathlib import Path
from types import SimpleNamespace
import subprocess
import sys
import tempfile
import time
import unittest
from unittest.mock import patch

BIN = Path(__file__).resolve().parents[1] / "bin"
sys.path.insert(0, str(BIN))
from memlib import monitor as m, monitor_cli as cli

NOW = 1728222222
SID = "1a2b3c4d-1111-2222-3333-444455556666"


def proc(**values):
    p = dict(pid=512309, ppid=4, name="codex", agent="codex", cpu=0, rss=1000, start=NOW - 3000)
    p.update(values)
    return p


def metrics(pressure="normal"):
    return dict(cpu=42, ram_total=4*m.GIB, ram_used=2*m.GIB, pressure=pressure, cores=2, swap_used=0)


def en(fr, english):
    return english


class Tracking(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.store = m.Store(tmp.name)
        self.store.root.mkdir(parents=True)
        self.tracker = m.Tracker(self.store)
        files = patch.object(m, "file_links", return_value={})
        files.start()
        self.addCleanup(files.stop)

    def tick(self, elapsed=0, rows=None, level="normal"):
        return self.tracker.update([proc()] if rows is None else rows, metrics(level), NOW + elapsed)

    def test_birth_and_sleep_restart_idle_clock(self):
        live, _ = self.tick(rows=[proc(cpu=2)])
        self.assertEqual(live["groups"][0]["state"], "active")
        for s in range(15, 301, 15):
            live, _ = self.tick(s)
        self.assertEqual(live["groups"][0]["state"], "idle")
        live, _ = self.tick(315, [proc(start=NOW + 305)])
        self.assertEqual(live["groups"][0]["state"], "unknown")
        live, _ = self.tick(5000)
        self.assertEqual(live["groups"][0]["quiet_since"], NOW + 5000)

    def test_sustained_pressure_spike_and_cooldown(self):
        for s in range(0, 120, 15):
            self.assertEqual(self.tick(s, level="warn")[1], [])
        live, alerts = self.tick(120, [proc(rss=2*m.GIB)], "warn")
        self.assertEqual([a["code"] for a in alerts], ["growth", "pressure"])
        self.assertEqual(self.tick(135, [proc(rss=2*m.GIB)], "warn")[1], [])
        self.assertEqual(self.tick(150, level="critical")[1][0]["code"], "critical")
        self.assertEqual(self.tick(165, level="critical")[1], [])

    def test_many_small_helpers_and_host_attribution(self):
        rows = [proc(ppid=10), proc(pid=10, name="Orca", agent="orca")]
        rows.extend(proc(pid=6000+i, name="node", agent="", ppid=proc()["pid"])
                    for i in range(m.TOOL_LIMIT))
        for s in range(0, 300, 15):
            self.assertFalse(self.tick(s, rows)[1])
        live, alerts = self.tick(300, rows)
        self.assertEqual(live["groups"][0]["host"], "Orca")
        self.assertEqual([(a["code"], a["tools"]) for a in alerts], [("accumulation", 200)])
        self.assertFalse(self.tick(315, rows)[1])

    def test_no_orphan_alarm_for_agent_or_shared_service(self):
        rows = [proc(ppid=1), proc(pid=6001, ppid=1, name="Orca", agent="orca"),
                proc(pid=6002, ppid=1, name="codedb", agent="")]
        for s in range(0, 1801, 15):
            live, alerts = self.tick(s, rows)
        self.assertEqual([a["pid"] for a in alerts], [6002])
        self.assertEqual([g["pid"] for g in live["groups"] if g["state"] == "suspect"], [6002])
        self.assertFalse(self.tick(1815, rows)[1])

    def test_history_and_expiry(self):
        live, alerts = self.tick(level="critical")
        self.store.save(live, alerts, True)
        with patch("time.time", return_value=NOW):
            d = self.store.read()
            self.assertFalse(d["running"])
            self.assertFalse(d["groups"])
            self.assertNotIn("groups", d["history"][0])
            points = self.store.read(details=True)["history"]
            self.assertEqual(points[0]["groups"][0]["pid"], proc()["pid"])
            self.assertNotIn("processes", points[0]["groups"][0])
        live, _ = self.tick(m.RETENTION + 1)
        self.store.save(live, [], True)
        with patch("time.time", return_value=live["ts"]):
            d = self.store.read()
            self.assertEqual(len(d["history"]), 1)
            self.assertEqual(d["alerts"], [])

    def test_collector_restart_preserves_links_but_stop_clears_them(self):
        link = self.store.root / "hook-512309-12345"
        link.touch()
        self.assertTrue(m.disable(self.store, restarting=True))
        self.assertTrue(link.exists())
        self.assertTrue(m.disable(self.store))
        self.assertFalse(link.exists())

    def test_history_limits_and_purge(self):
        for s in range(0, 240, 60):
            live, _ = self.tick(s)
            self.store.save(live, [], True)
        with patch("time.time", return_value=NOW + 240):
            d = self.store.read(limit=2)
            self.assertEqual([x["ts"] for x in d["history"]], [NOW+120, NOW+180])
            self.assertEqual(d["history"][-1]["largest"]["pid"], proc()["pid"])
        self.assertTrue(m.disable(self.store, purge=True))
        self.assertFalse(self.store.db.exists())

    @unittest.skipUnless(m.processes.supported(), "local POSIX process support")
    def test_private_storage_singleton_and_stale_snapshot(self):
        self.store.prepare()
        self.assertEqual(self.store.root.stat().st_mode & 0o777, 0o700)
        self.store.enabled.touch()
        with self.store.acquire() as won:
            self.assertTrue(won)
            with self.store.acquire() as second:
                self.assertFalse(second)
            self.store.save(self.tick()[0], [], True)
            with patch("time.time", return_value=NOW):
                self.assertTrue(self.store.read()["running"])
            with patch("time.time", return_value=NOW + 60):
                self.assertFalse(self.store.read()["running"])
        self.assertTrue(m.disable(self.store))
        self.assertFalse(self.store.enabled.exists())

    @unittest.skipUnless(m.processes.supported(), "local POSIX process support")
    def test_hook_matches_the_parent_not_nearby_sessions(self):
        pid = proc()["pid"]
        self.store.enabled.touch()
        with patch.object(m.processes, "snapshot", return_value=[proc(), proc(pid=pid+1)]), \
             patch("os.getppid", return_value=pid), patch("time.time", return_value=NOW):
            self.store.record_hook("claude", SID, "/secret/a")
            self.assertFalse(list(self.store.root.glob("hook-*")))
            self.store.record_hook("codex", SID, "/private/path/project")
        live, _ = self.tick(15, [proc(), proc(pid=pid+1)])
        self.assertEqual([(g["sid"], g["project"]) for g in live["groups"]], [(SID, "project"), ("", "")])
        self.assertNotIn("/private/", json.dumps(live))
        self.assertEqual(self.tick(30, [proc(start=NOW)])[0]["groups"][0]["sid"], "")

    def test_close_never_targets_active_reused_nested_or_unconfirmed(self):
        g = self.tick()[0]["groups"][0]
        g.update(source="hook", state="idle", quiet_since=NOW - 1900, sid=SID)
        m._write(self.store.root / ("hook-" + m.key(g)), dict(sid=SID, agent="codex", ts=NOW - 1900))
        args = SimpleNamespace(saved=True, confirm=cli.close_token(g, NOW))
        cases = [dict(state="active"), dict(source="file"), dict(sid=""), dict(kind="shared"),
                 dict(kind="unassigned"), dict(quiet_since=NOW - 15)]
        with patch.object(sys, "platform", "darwin"), patch("time.time", return_value=NOW), patch("os.kill") as kill, \
             patch.object(m.processes, "snapshot", return_value=[proc()]) as snapshot:
            for overrides in cases:
                with self.assertRaises(ValueError):
                    cli.closure(dict(g, **overrides), args, en, self.store)
            for rows in ([proc(start=NOW)], [proc(cpu=5)], [proc(), proc(pid=20202, ppid=g["pid"])]):
                snapshot.return_value = rows
                with self.assertRaises(ValueError):
                    cli.closure(g, args, en, self.store)
            snapshot.return_value = [proc()]
            with redirect_stdout(StringIO()):
                cli.closure(g, SimpleNamespace(saved=False, confirm=None), en, self.store)
                with self.assertRaises(ValueError):
                    cli.closure(g, SimpleNamespace(saved=True, confirm="stale"), en, self.store)
                for stamp in (NOW - 121, NOW + 1):
                    with self.assertRaises(ValueError):
                        cli.closure(g, SimpleNamespace(saved=True, confirm=cli.close_token(g, stamp)), en, self.store)
                kill.assert_not_called()
                cli.closure(g, args, en, self.store)
                kill.assert_called_once_with(g["pid"], cli.signal.SIGTERM)


class Discovery(unittest.TestCase):
    def test_open_file_ids_only_when_unambiguous(self):
        rows = m.processes.groups([proc()])
        lines = "p512309\nfcwd\nn/private/path/demo\nf8\nn/private/sessions/2026/10/24/rollout-date-" + SID + ".jsonl\n"
        with patch("subprocess.run", return_value=SimpleNamespace(stdout=lines)):
            info = m.file_links(rows)[m.key(proc())]
        self.assertEqual(info, dict(project="demo", source="file", sid=SID))
        with patch("subprocess.run", return_value=SimpleNamespace(stdout=lines + lines.replace(SID, "2" + SID[1:]))):
            self.assertFalse(m.file_links(rows)[m.key(proc())]["sid"])

    def test_status_does_not_enable_collection(self):
        with tempfile.TemporaryDirectory() as tmp:
            env = dict(os.environ, MEM_HUB=tmp, MEM_LANG="fr")
            out = subprocess.check_output([sys.executable, str(BIN / "mem"), "monitor", "--json"], env=env)
            self.assertFalse(json.loads(out)["enabled"])
            self.assertFalse(list(Path(tmp).iterdir()))
