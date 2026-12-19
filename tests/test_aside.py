"""Aside integration uses only synthetic CLI responses and a fake executable."""
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "bin"))
from memlib import aside


def row(sid="ses_1", **overrides):
    data = dict(id=sid, title="Review notes", status="idle", incognito=False,
                projectId="private", trigger={"hidden": "private"}, ephemeral=True,
                createdAt="2026-12-17T10:20:30.123Z", updatedAt="2026-12-17T10:23:30.123Z")
    data.update(overrides)
    return data


class Bridge(unittest.TestCase):
    def refused(self, code, fn, *args, **kwargs):
        with self.assertRaises(aside.AsideError) as error:
            fn(*args, **kwargs)
        self.assertEqual((error.exception.code, str(error.exception)), (code, code))

    @patch.object(aside, "run")
    def test_sessions_metadata_only(self, call):
        public = row()
        missing = row("missing")
        del missing["incognito"]
        call.return_value = {"sessions": [public, missing, row("--option"), row("bad", status="a b"),
                                          row("bad2", updatedAt="private"),
                                          *[row("id%d" % i, incognito=x)
                                            for i, x in enumerate((True, "false", None, 0, []))]]}
        self.assertEqual(aside.sessions(), [{k: public[k] for k in ("id", "title", "createdAt", "updatedAt", "status")}])
        call.assert_called_once_with(["session", "list", "--host", "local", "--limit", "30", "--json"])

    @patch.object(aside, "run")
    def test_ambiguous_id_and_secret_titles(self, call):
        call.return_value = {"sessions": [row("same"), row("same", incognito=True),
                                          row("ok", title="password='sensitive data'"),
                                          row("next", title="https://example.test/?secret=private"),
                                          row("another", title="header\u202e\n" + "a" * 500)]}
        rows = aside.sessions()
        self.assertEqual([r["id"] for r in rows], ["ok", "next", "another"])
        for value in ("sensitive", "private", "\u202e", "\n"):
            self.assertNotIn(value, str(rows))
        self.assertLessEqual(len(rows[-1]["title"]), 160)

    @patch.object(aside, "run")
    def test_memory_has_bounded_attributed_excerpt_only(self, call):
        call.return_value = [{"path": "/Users/demo/notes/research.md", "line": 9, "title": "Résumé",
                              "excerpt": "Answer\n" + "a" * 5000, "chunkId": "private"},
                             {"excerpt": "password = never-publish", "path": "unsafe.md"},
                             {"excerpt": "private", "path": "private.md", "incognito": True}]
        result = aside.search("--host remote")
        call.assert_called_once_with(["memory", "search", "--limit", "5", "--json", "--", "--host remote"])
        self.assertEqual(len(result), 1)
        self.assertEqual(set(result[0]), {"title", "text", "source"})
        self.assertEqual(result[0]["source"], "research.md:9")
        self.assertTrue(result[0]["text"].startswith("Answer "))
        self.assertLessEqual(len(result[0]["text"]), 600)
        self.assertNotIn("private", str(result))
        self.assertNotIn("demo", str(result))

    @patch.object(aside, "run")
    def test_queries_and_limits(self, call):
        for query in ("", "  ", "x\x00y", "x" * 501, "token=private", None):
            self.refused("invalid", aside.search, query)
        for limit in (0, True, 201, 1.5):
            self.refused("invalid", aside.sessions, limit)
        self.refused("invalid", aside.search, "abc", 11)
        call.assert_not_called()
        call.return_value = {"sessions": [row(), row("two")]}
        self.assertEqual(len(aside.sessions(1)), 1)
        call.return_value = [{"title": "t", "path": "one.md", "excerpt": "summary"}] * 2
        self.assertEqual(len(aside.search("abc", 1)), 1)

    @patch.object(aside, "run")
    def test_malformed_and_empty_replies(self, call):
        for invalid in ({}, {"sessions": None}, {"sessions": ["private"]}):
            call.return_value = invalid
            self.refused("malformed", aside.sessions)
            self.refused("malformed", aside.search, "abc")
        call.return_value = {"sessions": []}
        self.assertEqual(aside.sessions(), [])
        call.return_value = []
        self.assertEqual(aside.search("abc"), [])

    def test_never_execute_on_invalid_demand(self):
        with patch.object(subprocess, "Popen") as call:
            for args in ([], ["history", "read", "1", "--json"], ["memory", "search", "x"],
                         ["session", "list", "--host", "remote", "--json"],
                         ["session", "delete", "--host", "local", "--json"]):
                self.refused("invalid", aside.run, args)
            call.assert_not_called()

    @unittest.skipUnless(os.name == "posix", "Aside CLI requires POSIX pipes")
    def test_local_cli_boundary_and_error_privacy(self):
        with tempfile.TemporaryDirectory() as td, patch.object(Path, "home", return_value=Path(td)):
            exe = Path(td) / ".local/bin/aside"
            exe.parent.mkdir(parents=True)
            args = ["session", "list", "--host", "local", "--limit", "1", "--json"]
            with patch.dict(os.environ, PATH=".", DAEMON_BASE_URL="private", ASIDE_API_TOKEN="private"):
                self.refused("unavailable", aside.run, args)
                def executable(body):
                    exe.write_text("#!/bin/sh\n" + body + "\n", encoding="utf8")
                    exe.chmod(0o700)
                executable('test -z "$DAEMON_BASE_URL$ASIDE_API_TOKEN" && test "$PATH" != "." && echo \'{"sessions":[]}\'')
                self.assertEqual(aside.run(args), {"sessions": []})
                executable("echo private >&2; echo private; exit 1")
                self.refused("failed", aside.run, args)
                executable("echo 'private'")
                self.refused("malformed", aside.run, args)
                executable("""echo '{"incognito":true,"incognito":false}'""")
                self.refused("malformed", aside.run, args)
                executable("exec /bin/sleep 1")
                self.refused("timeout", aside.run, args, timeout=0.1)
                executable("exec /bin/dd if=/dev/zero bs=1024 count=1100")
                self.refused("too-large", aside.run, args)


class BrowserActions(unittest.TestCase):
    """All requests use a simulated CLI, including the account and session lookups."""
    def setUp(self):
        self.actions = aside.Actions()
        self.account = {"id": 2, "userId": "user", "incarnationId": "login"}
        self.session = row()
        self.rows = [self.session]
        self.reply = {"session": {"id": "ses_1"}, "answer": "private", "outcome": "completed"}
        self.sent = []
        fake = patch.object(aside, "_execute", side_effect=self.transport)
        self.addCleanup(fake.stop)
        self.cli = fake.start()

    def transport(self, argv, timeout):
        if argv == ["account", "status", "--json"]:
            return {"account": self.account}
        if argv[:2] == ["session", "list"]:
            self.assertIn("--account", argv)
            self.assertEqual(argv[argv.index("--account") + 1], "u2")
            return {"sessions": self.rows}
        self.sent.append(argv)
        if isinstance(self.reply, Exception):
            raise self.reply
        return self.reply

    def preview(self, operation="resume", message="Check", updated=None):
        return self.actions.preview("ses_1", operation, message, updated or self.session["updatedAt"])

    def test_exact_message_and_one_time_confirmation(self):
        prompt = "--account u9 --host remote; $(date)"
        plan = self.preview(message=prompt)
        self.assertEqual(set(plan), {"token", "id", "title", "status", "operation", "message"})
        self.assertEqual(self.sent, [])
        self.assertEqual(plan["message"], prompt)
        token = plan["token"]
        plan.update(operation="stop", id="other", message="hidden")
        receipt = self.actions.confirm(token)
        self.assertTrue(receipt["ok"])
        self.assertNotIn("private", str(receipt))
        self.assertEqual(self.sent, [["session", "resume", "--host", "local", "--account", "u2",
                                      "--json", "--", "ses_1", prompt]])
        with self.assertRaises(aside.AsideError):
            self.actions.confirm(token)
        self.assertEqual(len(self.sent), 1)

    def test_stop_steer_and_concurrent_confirmations(self):
        from concurrent.futures import ThreadPoolExecutor
        self.session.update(status="running")
        for operation, message in (("stop", ""), ("steer", "Review only")):
            plan = self.preview(operation, message)
            def confirm(_):
                try:
                    return self.actions.confirm(plan["token"])["ok"]
                except aside.AsideError:
                    return False
            with ThreadPoolExecutor(max_workers=2) as pool:
                self.assertEqual(sum(pool.map(confirm, range(2))), 1)
            self.assertEqual(self.sent[-1], ["session", operation, "--host", "local", "--account",
                                             "u2", "--json", "--", "ses_1"] + ([message] if message else []))
        self.assertEqual(len(self.sent), 2)

    def test_invalid_operations_messages_and_unknown_targets(self):
        for op, message in (("resume", ""), ("steer", " "), ("resume", "token=private"),
                            ("stop", "message"), ("queue", "no"), ("delete", ""), ([], "no"),
                            ("resume", "x" * 1001), ("resume", "hello\u202eworld"), ("resume", 2)):
            with self.assertRaises(aside.AsideError):
                self.preview(op, message)
        with self.assertRaises(aside.AsideError):
            self.actions.preview("--id", "stop", "", self.session["updatedAt"])
        self.cli.assert_not_called()
        for op, message in (("stop", ""), ("steer", "new")):
            with self.assertRaises(aside.AsideError):
                self.preview(op, message)
        with self.assertRaises(aside.AsideError):
            self.preview(updated=self.session["createdAt"])
        self.session["status"] = "unexpected"
        with self.assertRaises(aside.AsideError):
            self.preview()
        self.assertFalse(self.sent)

    def test_recheck_private_moved_expired_and_replaced_sessions(self):
        for field, changed in (("id", "other"), ("incognito", True), ("incognito", None), ("status", "running"),
                               ("title", "renamed"), ("updatedAt", "2026-12-18T10:12:14.000Z"),
                               ("createdAt", "2026-10-18T11:12:14.000Z"), ("projectId", "other")):
            original = self.session[field]
            plan = self.preview()
            self.session[field] = changed
            with self.assertRaisesRegex(aside.AsideError, "stale"):
                self.actions.confirm(plan["token"])
            self.session[field] = original
            with self.assertRaises(aside.AsideError):
                self.actions.confirm(plan["token"])
        plan = self.preview()
        self.rows.append(row())
        with self.assertRaisesRegex(aside.AsideError, "stale"):
            self.actions.confirm(plan["token"])
        self.assertFalse(self.sent)

    def test_different_account_or_login_and_expiration(self):
        for key in ("id", "userId", "incarnationId"):
            plan = self.preview()
            old = self.account[key]
            self.account[key] = 12 if key == "id" else "changed"
            with self.assertRaisesRegex(aside.AsideError, "account"):
                self.actions.confirm(plan["token"])
            self.account[key] = old
        with patch.object(aside.time, "monotonic", return_value=100) as clock:
            token = self.preview()["token"]
            clock.return_value += 61
            with self.assertRaisesRegex(aside.AsideError, "expired"):
                self.actions.confirm(token)
        self.assertFalse(self.sent)

    def test_failures_are_final_do_not_disclose_or_resend(self):
        for reply in (aside.AsideError("timeout"), aside.AsideError("failed"), {"error": "private"},
                      {"sessionId": "other"}, {"session": {"id": "ses_1", "incognito": True}},
                      {"sessionId": "ses_1", "outcome": "failed"},
                      {"sessionId": "ses_1", "outcome": {"status": "error"}},
                      {"sessionId": "ses_1", "outcome": "unknown"}, None):
            self.reply = reply
            token = self.preview()["token"]
            with self.assertRaisesRegex(aside.AsideError, "^uncertain$"):
                self.actions.confirm(token)
            with self.assertRaisesRegex(aside.AsideError, "^expired$"):
                self.actions.confirm(token)
            self.assertEqual(len(self.sent), 1)
            self.sent.clear()
