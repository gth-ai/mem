"""Live file matching uses synthetic metadata, never real accounts or transcripts."""
from contextlib import closing
import json
import os
from pathlib import Path
import sqlite3
import sys
import tempfile
import time
from types import SimpleNamespace
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "bin"))
from memlib import monitor as m

START = 1728222222
ONE = "1abc1234-1111-2222-3333-444455556666"
TWO = "2abc1234-1111-2222-3333-444455556666"


def group(agent, pid=101):
    proc = dict(pid=pid, ppid=1, name=agent, agent=agent, start=START, cpu=0, rss=1)
    return m.processes.groups([proc])[0]


def descriptors(pid, *paths):
    return f"p{pid}\nfcwd\nn/private/hidden/demo\n" + "".join(f"f{fd}\nn{path}\n" for fd, path in enumerate(paths, 3))


@unittest.skipIf(os.name == "nt", "POSIX file descriptors")
class Metadata(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.home = Path(temp.name)
        home = patch.object(Path, "home", return_value=self.home)
        home.start()
        self.addCleanup(home.stop)

    def links(self, stream, *groups):
        with patch.object(m.subprocess, "run", return_value=SimpleNamespace(stdout=stream)):
            found = m.file_links(groups)
        self.assertNotIn("hidden", repr(found))
        self.assertNotIn(str(self.home), repr(found))
        return [found[m.key(g)] for g in groups]

    def test_claude_registry_checks_birth_pid_and_session_id(self):
        path = self.home / ".claude/sessions/101.json"
        path.parent.mkdir(parents=True)
        record = dict(pid=101, procStart=time.asctime(time.gmtime(START)), sessionId=ONE,
                      cwd="/hidden/launch", name="hidden")
        path.write_text(json.dumps(record))
        with patch.object(m.subprocess, "run", side_effect=FileNotFoundError()):
            g = group("claude")
            self.assertEqual(m.file_links([g])[m.key(g)], dict(sid=ONE, project="launch", source="file"))
        for stale in (dict(pid=102), dict(procStart=time.asctime(time.gmtime(START-1))),
                      dict(sessionId="../hidden"), dict(procStart=None)):
            with self.subTest(stale=stale):
                path.write_text(json.dumps(dict(record, **stale)))
                self.assertEqual(self.links(descriptors(101), g)[0], dict(project="demo", sid="", source="process"))

    def test_conflicting_claude_evidence_is_not_linked(self):
        path = self.home / ".claude/sessions/101.json"
        path.parent.mkdir(parents=True)
        path.write_text(json.dumps(dict(pid=101, procStart=time.asctime(time.gmtime(START)), sessionId=ONE)))
        conflicting = descriptors(101, self.home / f".claude/projects/demo/{TWO}.jsonl")
        self.assertFalse(self.links(conflicting, group("claude"))[0]["sid"])

    def test_antigravity_two_sessions_same_cwd(self):
        root = self.home / ".gemini/antigravity-cli"
        stream = descriptors(101, root / f"presence/{ONE}.lock", root / f"brain/{TWO}/index")
        stream += descriptors(102, root / f"presence/{TWO}.lock")
        stream += descriptors(103, root / f"presence/{TWO}.lock", root / f"presence/{ONE}.lock")
        stream += descriptors(104, root / f"crashes/{ONE}.log", f"/unknown/.gemini/antigravity-cli/presence/{TWO}.lock")
        found = self.links(stream, *(group("agy", pid) for pid in range(101, 105)))
        self.assertEqual([r["sid"] for r in found], [ONE, TWO, "", ""])
        self.assertEqual([r["source"] for r in found], ["file", "file", "process", "process"])

    def test_codex_writer_and_rollout_match_but_unrelated_lock_is_ignored(self):
        root = self.home / ".codex"
        writer = root / f"thread-writer-locks/{ONE}.lock"
        stream = descriptors(101, writer)
        stream += descriptors(102, f"/unrelated/thread-writer-locks/{TWO}.lock")
        stream += descriptors(103, writer, root / f"sessions/2026/12/15/rollout-date-{ONE}.jsonl")
        found = self.links(stream, *(group("codex", pid) for pid in range(101, 104)))
        self.assertEqual([r["sid"] for r in found], [ONE, "", ONE])

    def test_codex_multiple_writers_require_one_user_and_all_known_children(self):
        root = self.home / "Library/Application Support/orca/codex-accounts" / ONE / "home"
        root.mkdir(parents=True)
        locks = [root / f"thread-writer-locks/{sid}.lock" for sid in (TWO, ONE)]
        stream = descriptors(101, *locks)
        def identify():
            return self.links(stream, group("codex"))[0]["sid"]
        self.assertEqual(identify(), "")
        with closing(sqlite3.connect(str(root / "state_5.sqlite"))) as db:
            db.execute("CREATE TABLE threads(id PRIMARY KEY, thread_source TEXT)")
            db.execute("INSERT INTO threads VALUES (?, 'user')", (ONE,))
            db.commit()
            self.assertEqual(identify(), "")
            for state, expected in (("user", ""), ("other", ""), ("subagent", ONE)):
                db.execute("INSERT OR REPLACE INTO threads VALUES (?, ?)", (TWO, state))
                db.commit()
                self.assertEqual(identify(), expected)

    def test_switching_session_resets_process_idle_time(self):
        g = group("codex")
        store = m.Store(str(self.home))
        tracker = m.Tracker(store)
        metrics = dict(cpu=0, ram_total=m.GIB, ram_used=1, pressure="normal", cores=1, swap_used=0)
        links = [{m.key(g): dict(project="same", source="file", sid=sid)} for sid in (ONE, TWO)]
        with patch.object(m, "file_links", side_effect=links):
            for elapsed in range(0, 61, m.INTERVAL):
                live, _ = tracker.update(g["processes"], metrics, START+elapsed)
        self.assertEqual(live["groups"][0]["sid"], TWO)
        self.assertEqual(live["groups"][0]["quiet_since"], START+60)
