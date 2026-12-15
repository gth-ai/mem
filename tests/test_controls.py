"""Session actions with a fake clock, synthetic local state and no network or real signals."""
import copy
from io import BytesIO
import json
import os
from pathlib import Path
import runpy
import shlex
import signal
import subprocess
import sys
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import Mock, patch

BIN = Path(__file__).resolve().parents[1] / "bin"
sys.path.insert(0, str(BIN))
from memlib import controls, live, monitor, processes

SID = "1a2b3c4d-1111-2222-3333-444455556666"
OTHER = "2a2b3c4d-1111-2222-3333-444455556666"
PID, START = 500001, 1728222222
PORT = 7717
HEADERS = {"Host": "localhost:7717", "Origin": "http://localhost:7717", "X-Mem-Control": "1",
           "Sec-Fetch-Site": "same-origin", "Content-Type": "application/json; charset=utf-8"}


def proc(**values):
    base = dict(pid=PID, ppid=10, start=START, agent="codex", name="codex", cpu=0, rss=2048)
    base.update(values)
    return base


def en(fr, english):
    return english


class Post(unittest.TestCase):
    def test_only_our_local_json_clients(self):
        self.assertTrue(controls.valid_request(HEADERS, PORT))
        for field, value in (("Host", "example.com"), ("Origin", ""), ("Origin", "http://localhost:7718"),
                             ("Sec-Fetch-Site", "cross-site"), ("X-Mem-Control", ""),
                             ("Content-Type", "text/plain"), ("Transfer-Encoding", "chunked")):
            self.assertFalse(controls.valid_request({**HEADERS, field: value}, PORT))

    def test_post_dispatch_in_memory(self):
        # Capture the handler class. No socket is opened and no real hub is touched.
        with tempfile.TemporaryDirectory() as home, patch.dict(os.environ, HOME=home, USERPROFILE=home,
                MEM_HUB=str(Path(home) / "memory")), patch("http.server.ThreadingHTTPServer") as server, \
                patch.object(controls, "Controls") as constructor, patch.object(sys, "path", list(sys.path)):
            runpy.run_path(str(BIN / "mem"))["ui_serve"](PORT)
        handler = server.call_args.args[1]
        api = constructor.return_value
        api.preview.return_value = {"token": "sample"}
        api.confirm.return_value = {"ok": True}

        def post(endpoint, payload=b"{}", **headers):
            req = SimpleNamespace(path="/api/control/" + endpoint, connection=Mock(), rfile=BytesIO(payload),
                                  server=SimpleNamespace(server_port=PORT),
                                  headers={**HEADERS, "Content-Length": str(len(payload)), **headers},
                                  send=lambda status, data: (status, json.loads(data)))
            return handler.do_POST(req)

        self.assertEqual(post("stop")[0], 404)
        self.assertEqual(post("preview", Origin="null")[0], 403)
        self.assertEqual(post("preview", **{"Content-Length": "2049"})[0], 413)
        for bad in (b"[]", b'{"action": 3}', b"{", b"\xff"):
            self.assertEqual(post("preview", bad)[0], 400)
        api.preview.assert_not_called()
        self.assertEqual(post("preview", b'{"action":"stop"}'), (200, {"token": "sample"}))
        api.preview.assert_called_once_with({"action": "stop"})
        self.assertEqual(post("confirm", b'{"token":"sample"}'), (200, {"ok": True}))
        api.confirm.assert_called_once_with({"token": "sample"})
        api.confirm.side_effect = ValueError("stale")
        self.assertEqual(post("confirm")[0], 409)


class Actions(unittest.TestCase):
    def fake(self, obj, name, *args, **kw):
        patcher = patch.object(obj, name, *args, **kw)
        self.addCleanup(patcher.stop)
        return patcher.start()

    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.cwd = tmp.name
        self.session = dict(agent="codex", id=SID, cwd=self.cwd, title="A local session", last=START)
        self.hub = live.Hub(tmp.name, lambda: [self.session], lambda s: s, lambda: [], lambda: [], lambda: [], en)
        self.actions = controls.Controls(self.hub, "mem", "en")
        self.request = dict(action="stop", pid=PID, start=START, sid=SID)
        self.rows = [proc()]
        self.group = dict(processes.groups(self.rows)[0], source="file", sid=SID, project="demo", state="idle")
        self.state = dict(enabled=True, running=True, groups=[self.group])
        self.link_sid = SID
        self.launch = (self.cwd, ("/usr/local/bin/codex", "resume", SID))
        self.fake(sys, "platform", "darwin")
        self.fake(self.hub.store, "read", side_effect=lambda **kw: copy.deepcopy(self.state))
        self.refresh = self.fake(self.hub.store, "request_sample")
        self.fake(processes, "snapshot", side_effect=lambda: self.rows)
        self.fake(monitor, "file_links", side_effect=lambda groups: {
            monitor.key(g): dict(sid=self.link_sid, source="file") for g in groups})
        self.fake(live, "plan", side_effect=lambda session, homes: self.launch if session else None)
        self.clock = self.fake(controls.time, "monotonic", return_value=100)
        self.fake(controls.time, "time", return_value=START + 1200)
        self.fake(controls.time, "sleep")
        self.kill = self.fake(os, "kill")
        self.stopped = self.fake(controls, "_stopped", return_value=True)
        self.terminal = self.fake(controls, "terminal")
        self.run = self.fake(subprocess, "run")

    def token(self, action="stop"):
        request = (dict(action="resume", agent="codex", sid=SID) if action == "resume"
                   else dict(self.request, action=action))
        preview = self.actions.preview(request)
        self.assertNotIn("launch", preview)
        self.assertNotIn("members", preview)
        return dict(token=preview["token"], confirmed=True, saved=action in ("stop", "restart"))

    def test_safety_checks_and_expiry(self):
        for extra in (dict(pid=True), dict(start=0), dict(cmd="injected"), dict(sid=OTHER)):
            with self.assertRaises(ValueError):
                self.actions.preview(dict(self.request, **extra))
        for changes in (dict(confirmed=1), dict(saved=False), dict(token="unknown"), dict(pid=999)):
            with self.assertRaises(ValueError):
                self.actions.confirm(dict(self.token(), **changes))
        body = self.token()
        self.clock.return_value += 91
        with self.assertRaises(ValueError):
            self.actions.confirm(body)
        self.kill.assert_not_called()
        self.terminal.assert_not_called()

    def test_stale_pid_activity_identity_or_children_aborts(self):
        for rows in ([proc(start=START+1)], [proc(cpu=24)], [proc(), proc(pid=PID+1)],
                     [proc(), proc(pid=PID+1, ppid=PID, name="codedb", agent="")]):
            body = self.token()
            self.rows = rows
            with self.assertRaises(ValueError):
                self.actions.confirm(body)
            self.rows = [proc()]
        body = self.token()
        self.link_sid = OTHER
        with self.assertRaises(ValueError):
            self.actions.confirm(body)
        self.kill.assert_not_called()

    def test_declines_shell_nested_agent_and_conflicting_hook(self):
        for name, agent in (("bash", ""), ("claude", "claude")):
            self.rows = [proc(), proc(pid=PID+1, ppid=PID, agent=agent, name=name)]
            with self.assertRaises(ValueError):
                self.token()
        self.rows = [proc()]
        with patch.object(monitor, "_read", return_value=dict(agent="codex", sid=OTHER)):
            with self.assertRaises(ValueError):
                self.token()
        self.kill.assert_not_called()

    def test_new_activity_or_changed_tree_during_lookup_cancels_stop(self):
        body = self.token()
        self.session["last"] += 1
        with self.assertRaises(ValueError):
            self.actions.confirm(body)
        for rows in ([proc(start=START+1)], [proc(), proc(pid=PID+1, ppid=PID, agent="claude", name="claude")]):
            body = self.token()
            with patch.object(processes, "snapshot", side_effect=[self.rows, rows]):
                with self.assertRaises(ValueError):
                    self.actions.confirm(body)
        self.kill.assert_not_called()

    def test_unidentified_agent_blocks_duplicate_resume(self):
        self.link_sid = ""
        with self.assertRaises(ValueError):
            self.token("resume")
        self.assertFalse(self.hub.resumable(self.session, [dict(self.group, sid="")]))
        self.terminal.assert_not_called()

    def test_links_use_deepest_containing_project_and_exact_thread(self):
        self.hub.stores = lambda: [
            dict(kind="projet", real=self.cwd, label="site"),
            dict(kind="projet", real=self.cwd + "/docs", label="docs")]
        self.session["cwd"] = self.cwd + "/docs/test"
        thread = dict(root=self.cwd, name="update", sessions=[dict(agent="codex", id=SID)])
        self.hub.work = lambda: [thread]
        row = self.hub.read()["groups"][0]
        self.assertEqual(row["store"], "docs")
        self.assertEqual(row["thread"]["key"], live.thread_key(thread))
        self.session["cwd"] = self.cwd + "-other/docs"
        thread["sessions"][0]["agent"] = "agy"
        row = self.hub.read()["groups"][0]
        self.assertEqual(row["store"], "")
        self.assertIsNone(row["thread"])

    def test_stop_signals_only_root_and_token_is_single_use(self):
        self.rows.append(proc(pid=PID+1, ppid=PID, agent="", name="MCP"))
        body = self.token()
        self.kill.assert_not_called()
        self.assertEqual(self.actions.confirm(body), {"ok": True})
        with self.assertRaises(ValueError):
            self.actions.confirm(body)
        self.kill.assert_called_once_with(PID, signal.SIGTERM)
        self.terminal.assert_not_called()
        self.refresh.assert_called_once()
        self.assertIn(("codex", SID), self.hub.recent)

    def test_restart_waits_for_exit_and_uses_selected_plan(self):
        body = self.token("restart")
        self.stopped.side_effect = [False, True]
        self.assertEqual(self.actions.confirm(body), {"ok": True})
        self.kill.assert_called_once_with(PID, signal.SIGTERM)
        self.assertEqual(self.stopped.call_count, 2)
        self.terminal.assert_called_once_with(self.launch)
        self.assertNotIn(("codex", SID), self.hub.recent)
        self.assertIn(("codex", SID), self.hub.launched)

    def test_restart_timeout_never_escalates_or_relaunches(self):
        self.stopped.return_value = False
        with self.assertRaises(ValueError):
            self.actions.confirm(self.token("restart"))
        self.kill.assert_called_once_with(PID, signal.SIGTERM)
        self.terminal.assert_not_called()

    def test_resume_declines_existing_changed_or_repeated_launch(self):
        with self.assertRaises(ValueError):
            self.token("resume")
        self.rows = [proc(name="other", agent="")]
        self.state["groups"] = []
        stale = self.token("resume")
        self.launch = self.cwd, ("/opt/homebrew/bin/codex", "resume", SID)
        with self.assertRaises(ValueError):
            self.actions.confirm(stale)
        self.terminal.assert_not_called()
        self.actions.confirm(self.token("resume"))
        with self.assertRaises(ValueError):
            self.token("resume")
        self.terminal.assert_called_once_with(self.launch)
        self.kill.assert_not_called()

    def test_monitor_changes_require_confirmation_of_the_same_state(self):
        with patch.object(monitor, "disable", return_value=True) as disable, \
                patch.object(monitor, "enable", return_value=True) as enable:
            preview = self.actions.preview({"action": "restart-monitor"})
            self.state["running"] = False
            with self.assertRaises(ValueError):
                self.actions.confirm(dict(token=preview["token"], confirmed=True, saved=False))
            disable.assert_not_called()
            enable.assert_not_called()
            preview = self.actions.preview({"action": "restart-monitor"})
            self.actions.confirm(dict(token=preview["token"], confirmed=True, saved=False))
            disable.assert_called_once_with(self.hub.store, restarting=True)
            enable.assert_called_once_with(self.hub.store, "mem", "en", True)

    def test_open_selects_a_known_application_instead_of_user_input(self):
        self.group.update(kind="shared", agent="orca", sid="")
        request = dict(self.request, action="open", sid="")
        with patch.object(Path, "is_dir", return_value=True):
            with self.assertRaises(ValueError):
                self.actions.preview(dict(request, app="/tmp/app"))
            action = self.actions.preview(request)
            self.run.assert_not_called()
            self.actions.confirm(dict(token=action["token"], confirmed=True, saved=False))
            self.assertEqual(self.run.call_args.args[0], ["/usr/bin/open", "/Applications/Orca.app"])
        self.kill.assert_not_called()

    def test_live_links_are_exact_duplicate_sessions_are_protected(self):
        self.state["groups"].append(dict(self.group, pid=PID+1))
        view = self.hub.read(brief=True)
        for row in view["groups"]:
            self.assertEqual(row["title"], self.session["title"])
            self.assertFalse(row["can_stop"] or row["can_restart"])
            self.assertNotIn("processes", row)
        self.hub.sessions = lambda: [self.session, dict(self.session)]
        self.assertIsNone(self.hub.scan(refresh=True)[("codex", SID)])


class Launch(unittest.TestCase):
    def test_plan_uses_exact_account_directory_and_validates_session(self):
        with tempfile.TemporaryDirectory() as cwd, patch.object(sys, "platform", "darwin"), \
                patch.object(live.shutil, "which", return_value="/usr/local/bin/codex"):
            root = Path(cwd) / "a local account" / "sessions"
            session = dict(cwd=cwd, agent="codex", id=SID, path=str(root / "local.jsonl"))
            self.assertEqual(live.plan(session, [str(root)]),
                             (os.path.realpath(cwd), ("/usr/bin/env", "CODEX_HOME=" + str(root.resolve().parent),
                                                      "/usr/local/bin/codex", "resume", SID)))
            self.assertIsNone(live.plan(session, []))
            for change in (dict(agent="unknown"), dict(id="bad id"), dict(cwd="relative"),
                           dict(agent="agy", app="antigravity")):
                self.assertIsNone(live.plan(dict(session, **change), [str(root)]))

    @unittest.skipIf(os.name == "nt", "POSIX command file")
    def test_command_is_quoted_private_and_never_run_in_tests(self):
        create = tempfile.mkstemp
        with tempfile.TemporaryDirectory() as root, \
                patch.object(tempfile, "mkstemp", side_effect=lambda **kw: create(dir=root, **kw)), \
                patch.object(subprocess, "run") as run:
            cwd = "/tmp/Jean's $(echo x) & team"
            argv = ("/usr/bin/env", "CODEX_HOME=/tmp/user's home", "/a b/codex", "resume", SID)
            controls.terminal((cwd, argv))
            command = run.call_args.args[0]
            self.assertEqual(command[:3], ["/usr/bin/open", "-b", "com.apple.Terminal"])
            path = Path(command[-1])
            self.assertEqual(path.stat().st_mode & 0o777, 0o700)
            script = path.read_text(encoding="utf8").splitlines()
            self.assertEqual(script[:2], ["#!/bin/sh", '/bin/rm -f "$0"'])
            self.assertEqual(shlex.split(script[2]), ["cd", cwd, "||", "exit", "1"])
            self.assertEqual(shlex.split(script[3]), ["exec", *argv])
            run.side_effect = OSError()
            with self.assertRaises(OSError):
                controls.terminal((cwd, argv))
            self.assertEqual(list(Path(root).iterdir()), [path])
