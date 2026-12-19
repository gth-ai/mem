"""Fictional already-open tabs. Never invoke a browser or the network."""
import hashlib
import json
from pathlib import Path
import sys
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "bin"))
from memlib import webproof as proof


URL = "https://docs.example.org/Guide-v3/"
QUOTE = "Le délai est de 30 jours"


def reply(data):
    line = "MEM_WEB_PROOF_29 " + json.dumps(data, ensure_ascii=False)
    return {"run": {"content": [{"type": "text", "text": line + "\n✔︎ Done\n[system] Extra"}], "error": None}}


class OpenSource(unittest.TestCase):
    def setUp(self):
        guard = patch.object(proof.aside, "run")
        self.addCleanup(guard.stop)
        self.run = guard.start()

    def test_explicit_exact_tab_no_navigation_or_model(self):
        body = "Intro.\nLe de\u0301lai est   de 30\u00a0jours. Secret marker."
        self.run.return_value = reply({"url": URL, "text": body})
        result = proof.check(URL, QUOTE)
        self.assertEqual((result["status"], result["url"]), ("matches", URL))
        self.assertEqual(set(result), {"status", "url", "checkedAt", "reason", "fingerprint"})
        normalized = "Intro. Le délai est de 30 jours. Secret marker."
        digest = hashlib.sha256(normalized.encode()).hexdigest()
        self.assertEqual(result["fingerprint"], "sha256:" + digest)
        self.assertRegex(result["checkedAt"], r"^\d{4}-\d\d-\d\dT\d\d:\d\d:\d\dZ$")
        self.assertNotIn("Secret marker", json.dumps(result))
        self.run.assert_called_once()
        argv = self.run.call_args.args[0]
        self.assertEqual(argv[:-1], ["repl", "--host", "local", "--json", "--agent", "other",
                                     "--title", "mem source"])
        self.assertIn(json.dumps(URL), argv[-1])
        self.assertNotIn("30 jours", argv[-1])
        self.assertIn("attachBrowserTab(", argv[-1])
        self.assertIn("closeTab(", argv[-1])
        self.assertGreaterEqual(argv[-1].count("tab.url() !== wanted"), 2)
        for operation in ("openTab(", "goto(", "fetch(", "click(", "history.", "cookies("):
            self.assertNotIn(operation, argv[-1])

    def test_reject_ambiguous_sensitive_and_local_urls_before_calling_aside(self):
        for url in (None, [], "", "file:///tmp/source", "https://localhost/", "http://example.org",
                    "https://127.0.0.1/", "https://[::1]/", "https://2130706433/", "https://0x7f000001/",
                    "https://0.0.0.0", "https://host.local/foo", "https://secret.internal/",
                    "https://me:pass@example.org", "https://example.org:443", "https://example.org.",
                    "https://xn--e1afmkfd.org", "https://localhost.example.org", "https://user@public.org",
                    URL + "?token=hidden", URL + "#section", URL + "token/secret", URL + "login/",
                    URL + "../page", URL + "%2e%2e/page", URL + "a\\b", URL + "a\nb",
                    URL + "/domain", URL + "sk-" + "k" * 36, URL + "abc');openTab('x')", URL + "x" * 512):
            with self.subTest(url=url):
                result = proof.check(url, QUOTE)
                self.assertEqual(result["reason"], "invalid-url")
                self.assertEqual(result["url"], "")
        for quote in (None, {}, "", "short", "        \t", "a" * 501, "message\x00", ".......!!!"):
            self.assertEqual(proof.check(URL, quote)["reason"], "invalid-quote")
        self.run.assert_not_called()

    def test_transport_allows_only_the_fixed_program_and_an_exact_safe_url(self):
        argv = proof._command(URL)
        self.assertTrue(proof.valid_command(argv))
        for altered in (argv[:-1], argv + ["extra"], ["exec"] + argv[1:],
                        argv[:-1] + [argv[-1] + "await openTab('x');"],
                        proof._command("https://localhost/"), proof._command(URL + "?token=private")):
            self.assertFalse(proof.valid_command(altered))

    def test_numeric_boundaries_and_literal_matching(self):
        self.run.return_value = reply({"url": URL, "text": "The price is 1234.56 EUR"})
        for excerpt in ("price is 123", "price is 1234", "price is .*", "PRICE IS 1234", "1234.56 EU"):
            self.assertEqual(proof.check(URL, excerpt)["status"], "missing")
        self.assertEqual(proof.check(URL, "price is 1234.56")["status"], "matches")

    def test_comma_decimal_and_numeric_suffix(self):
        self.run.return_value = reply({"url": URL, "text": "Montant 1234,56 dollars."})
        for part in ("Montant 1234", "56 dollars"):
            self.assertEqual(proof.check(URL, part)["status"], "missing")
        self.assertEqual(proof.check(URL, "1234,56 dollars")["status"], "matches")

    def test_absent_changed_or_ambiguous_tab_is_inconclusive(self):
        for reason in ("not-open", "changed", "ambiguous", "empty", "editable", "too-large"):
            self.run.return_value = reply({"reason": reason})
            result = proof.check(URL, QUOTE)
            self.assertEqual((result["status"], result["reason"]), ("unavailable", reason))
            self.assertEqual((result["fingerprint"], result["url"]), ("", ""))

    def test_malformed_duplicate_and_truncated_results_fail_closed(self):
        fixture = reply({"url": URL, "text": QUOTE})
        blocks = fixture["run"]["content"]
        for raw in (None, [], {}, {"run": {"content": blocks, "error": "private"}},
                    {"run": {"content": blocks * 2}},
                    {"run": {"content": [{"type": "text", "text": "MEM_WEB_PROOF_29 {truncated"}]}},
                    reply({"url": URL, "text": "a" * 120001}), reply({"url": URL, "text": ""}),
                    reply({"url": URL, "text": "\ufffd"}), reply({"reason": ["private"]}),
                    reply({"url": URL + "moved", "text": QUOTE}), reply({"url": URL, "text": [QUOTE]})):
            self.run.return_value = raw
            result = proof.check(URL, QUOTE)
            self.assertEqual(result["status"], "unavailable")
            self.assertNotIn("private", json.dumps(result))
            self.assertFalse(result["fingerprint"])

    def test_browser_error_never_echoes_raw_text_or_falls_back(self):
        self.run.side_effect = proof.aside.AsideError("failed")
        result = proof.check(URL, QUOTE)
        self.assertEqual((result["status"], result["reason"]), ("unavailable", "aside-unavailable"))
        self.run.assert_called_once()


class LocalEvidence(unittest.TestCase):
    def setUp(self):
        import os
        import runpy
        import tempfile
        home = tempfile.TemporaryDirectory()
        self.addCleanup(home.cleanup)
        self.root = Path(home.name).resolve()
        hub = self.root / "hub"
        with patch.dict(os.environ, HOME=str(self.root), USERPROFILE=str(self.root), MEM_HUB=str(hub)):
            self.module = runpy.run_path(str(Path(__file__).resolve().parents[1] / "bin/mem"))
        self.path = self.root / ".claude/projects/fiction/memory/test.md"
        self.path.parent.mkdir(parents=True)
        self.path.write_text("---\nsource: " + URL + "\n---\n" + QUOTE, encoding="utf8")
        self.note = self.module["raw_memory"](str(self.path))
        self.body = dict(action="verify", path=str(self.path), url=URL, quote=QUOTE,
                         revision=self.module["history"].digest(self.note["text"]))

    def test_evidence_never_edits_or_requalifies_a_note(self):
        request = self.module["aside_request"]
        latest = self.module["latest_web_evidence"]
        before = self.path.read_bytes()
        with patch.object(proof.aside, "run", return_value=reply({"url": URL, "text": "prefix " + QUOTE})):
            result = request(self.body)
        self.assertEqual(result["status"], "matches")
        self.assertEqual(self.path.read_bytes(), before)
        self.assertEqual(latest(self.note), result)
        persisted = Path(self.module["web_evidence_path"](self.note)).read_text(encoding="utf8")
        self.assertNotIn("prefix", persisted)
        self.assertNotIn("30 jours", persisted)
        with patch.object(proof.aside, "run", return_value=reply({"reason":"not-open"})):
            self.assertEqual(request(self.body)["status"], "unavailable")
        self.assertIsNone(latest(self.note))
        with patch.object(proof.aside, "run", return_value=reply({"url": URL, "text": "changed"})):
            self.assertEqual(request(self.body)["status"], "missing")
        self.path.write_text("different", encoding="utf8")
        self.assertIsNone(latest(self.module["raw_memory"](str(self.path))))

    def test_no_unbound_requests_no_cross_revision_evidence(self):
        with patch.object(proof.aside, "run") as call:
            for changes in ({"url": URL + "other"}, {"revision": "0"*64}, {"quote": "another passage"},
                            {"path": str(self.root / "test.md")}, {"arbitrary": "extra"}):
                with self.assertRaises(ValueError):
                    self.module["aside_request"]({**self.body, **changes})
            call.assert_not_called()
            def change(*args, **kwargs):
                self.path.write_text("changed during read", encoding="utf8")
                return reply({"url": URL, "text": QUOTE})
            call.side_effect = change
            with self.assertRaises(ValueError):
                self.module["aside_request"](self.body)
            self.assertIsNone(self.module["latest_web_evidence"](self.note))

    def test_sources_reject_query_instead_of_truncating(self):
        note = dict(qualification={"source": URL + "?private=1"}, body=URL + "#fragment")
        self.assertEqual(proof.sources(note), [])
        note["body"] = "[source](" + URL + ")"
        self.assertEqual(proof.sources(note), [URL])
