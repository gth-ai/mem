"""A memory is evidence for a claim, never permission to act."""
import hashlib
import json
import os
from pathlib import Path
import shutil
import sys
import unicodedata
import unittest
from types import SimpleNamespace
from unittest.mock import patch

from test_mem import CLI, Sandbox

sys.path.insert(0, str(CLI.parent))
from memlib import checks, corrections, retrieval


OBSERVED = ("--observed-target", "staging", "--observed-origin", "ADR-18", "--observed-revision", "r1")


class BeforeUse(Sandbox):
    def decision(self, name="limit", body="Rate: 200", scope="staging", *extra):
        self.mem("add", name, "--desc", "Service limit", "--body", body, "--kind", "decision",
                 "--scope", scope, "--state", "verified", "--source", "Minutes",
                 "--origin", "ADR-18", "--source-revision", "r1", *extra)
        return self.memories / (name + ".md")

    def check(self, *extra, name="limit", use="modify", target="staging", code=2):
        return json.loads(self.mem("check", name, "--use", use, "--target", target, "--json", *extra, code=code))

    def test_actual_scope_origin_and_revision_are_distinct(self):
        self.decision()
        self.assertEqual(self.check(target="")["reason"], "target")
        self.assertEqual(self.check(target="Staging")["reason"], "scope")
        self.assertEqual(self.check("--observed-target", "production")["reason"], "target_changed")
        self.assertEqual(self.check("--observed-revision", "r2")["reason"], "source_changed")
        self.assertEqual(self.check("--observed-origin", "ADR-88")["reason"], "source_changed")
        self.assertEqual(self.check(*OBSERVED[:4])["level"], "verify")
        for use, advice in (("modify", "live state"), ("delete", "recovery"), ("publish", "publication rights")):
            row = self.check(*OBSERVED, use=use, code=0)
            self.assertEqual(row["level"], "matched")
            self.assertIn("No permission", row["message"])
            self.assertIn(advice, row["next"])

    def test_relative_evidence_uses_selected_folder(self):
        other = self.home / "other"
        other.mkdir()
        (self.project / "source").write_bytes(b"wrong")
        (other / "source").write_bytes(b"right")
        self.mem("add", "Limit", "--desc", "Limit", "--state", "verified", "--source", "Minutes",
                 "--scope", "staging", "--origin", "ADR-18", "--evidence-file", "source", "--cwd", other)
        row = self.check(*OBSERVED[:4], "--evidence-file", "source", "--cwd", other, code=0)
        self.assertEqual(row["source_revision"], "sha256:" + hashlib.sha256(b"right").hexdigest())
        self.mem("check", "limit", "--use", "test", "--cwd", other, "--global", code=1)

    def test_duplicate_input_and_empty_expectation(self):
        self.decision()
        row = json.loads(self.mem("check", "limit", "LIMIT", "--use", "test", "--json"))
        self.assertEqual(row["shared_origins"], [])
        self.mem("check", "limit", "--use", "test", "--expect", "", code=1)
        self.assertEqual(self.check("--expect", "0"*64, use="test")["level"], "stop")

    def test_summary_conflict_and_missing_reference(self):
        self.decision(body="Rate: 200\nDate: A")
        self.mem("add", "Other", "--desc", "Rate: 100", "--body", "Date: B", "--scope", "staging")
        self.assertEqual(self.check(*OBSERVED)["reason"], "conflict")
        self.mem("add", "Other", "--update", "--desc", "Notes", "--body", "Date: B")
        self.assertEqual(self.check(*OBSERVED, code=0)["level"], "matched")
        self.mem("add", "Other", "--update", "--desc", "See [[missing]]", "--body", "Date: B")
        self.assertEqual(self.check(name="other")["reason"], "link")

    def test_exact_local_reference_only(self):
        self.decision("limit", "Global rule", "staging", "--global")
        self.assertEqual(self.check()["reason"], "identity")
        self.assertEqual(self.check("--global")["reason"], "evidence")
        path = self.decision()
        self.assertEqual(self.check(name="lim")["reason"], "identity")
        shutil.copyfile(path, path.with_name("duplicate.md"))
        self.assertEqual(self.check(*OBSERVED)["level"], "stop")
        self.mem("check", path, "--use", "test", code=1)

    def test_sensitive_input_never_in_reply_or_provenance(self):
        sensitive = "sk-" + "a" * 34
        path = self.decision()
        old = path.read_bytes()
        for option in ("--scope", "--origin", "--source-revision"):
            self.mem("review", "limit", "--state", "verified", "--source", "Minutes", option, sensitive, code=1)
            self.mem("add", "Other", "--desc", "test", option, sensitive, "--force", code=1)
        self.assertEqual(old, path.read_bytes())
        self.assertNotIn(sensitive, self.mem("check", "limit", "--use", "modify", "--target", sensitive, code=1))

    def test_version_bound_to_use_and_direct_links(self):
        link = self.decision("support", "Source rule")
        path = self.decision(body="Rate: 200\n[[support]]")
        stamp = self.check()["fingerprint"]
        self.assertEqual(self.check(*OBSERVED, "--expect", stamp, code=0)["level"], "matched")
        self.assertEqual(self.check(*OBSERVED, "--expect", stamp, use="publish")["reason"], "changed")
        self.mem("review", "support", "--state", "verified", "--source", "Other source")
        self.assertEqual(self.check(*OBSERVED, "--expect", stamp)["reason"], "changed")
        link.unlink()
        self.assertEqual(self.check(*OBSERVED)["reason"], "link")
        path.write_text(path.read_text(encoding="utf8") + "New\n", encoding="utf8")
        self.assertEqual(self.check(*OBSERVED)["reason"], "changed")

    def test_new_verification_requires_new_preview(self):
        self.decision()
        stamp = self.check()["fingerprint"]
        self.mem("review", "limit", "--state", "verified", "--source", "Minutes", "--source-revision", "r2")
        fresh = (*OBSERVED[:-1], "r2")
        self.assertEqual(self.check(*fresh, "--expect", stamp)["level"], "stop")
        self.assertEqual(self.check(*fresh, code=0)["level"], "matched")

    def test_follow_current_without_silently_substituting_it(self):
        self.decision()
        self.decision("next")
        self.decision("latest")
        self.mem("review", "limit", "--replace-with", "next")
        self.mem("review", "next", "--replace-with", "latest")
        row = self.check(*OBSERVED)
        self.assertEqual((row["level"], row["current"]), ("stop", "latest"))
        self.mem("review", "latest", "--state", "retired")
        self.assertFalse(self.check()["current"])
        self.assertEqual(self.check(name="latest")["reason"], "retired")
        self.assertIn("History only", self.check(name="latest", use="explain", code=0)["message"])

    def test_conflict_scope_and_repeated_origins(self):
        self.decision()
        self.decision("other", "Rate: 100", "production")
        self.decision("copy")
        row = json.loads(self.mem("check", "limit", "copy", "--use", "modify", "--target", "staging", "--json", code=2))
        self.assertEqual(row["shared_origins"], [["limit", "copy"]])
        self.assertEqual([r["reason"] for r in row["items"]], ["evidence", "evidence"])
        self.mem("check", "limit", "copy", "--use", "modify", "--target", "staging", *OBSERVED, code=1)
        self.decision("new", "Rate: 300")
        self.assertEqual(self.check(*OBSERVED)["reason"], "conflict")
        self.mem("review", "new", "--state", "retired")
        self.assertEqual(self.check(*OBSERVED, code=0)["level"], "matched")

    def test_explicit_file_only_and_no_fallback_after_change(self):
        evidence = self.project / "authorized-evidence.txt"
        data = b"Rate = 200\r\n"
        evidence.write_bytes(data)
        self.mem("add", "Limit", "--desc", "Limit", "--state", "verified", "--source", "Minutes",
                 "--scope", "staging", "--origin", "ADR-18", "--evidence-file", evidence)
        text = (self.memories / "limit.md").read_text(encoding="utf8")
        self.assertNotIn(evidence.name, text)
        self.assertIn("sha256:" + hashlib.sha256(data).hexdigest(), text)
        compare = (*OBSERVED[:4], "--evidence-file", evidence)
        self.assertEqual(self.check(*compare, code=0)["level"], "matched")
        evidence.write_bytes(b"Rate = 300")
        self.assertEqual(self.check(*compare)["reason"], "source_changed")
        self.mem("review", "limit", "--state", "verified", "--source", "Minutes", "--evidence-file", evidence)
        self.assertEqual(self.check(*compare, code=0)["level"], "matched")
        evidence.unlink()
        self.mem("check", "limit", "--use", "publish", "--target", "staging", *compare, code=1)
        self.assertEqual(self.check()["reason"], "evidence")

    def test_file_clocks_are_stable_per_interface(self):
        path = self.project / "source"
        path.write_bytes(b"test")
        st = path.lstat()
        def sample(clock, ino=st.st_ino):
            return SimpleNamespace(st_dev=st.st_dev, st_ino=ino, st_mode=st.st_mode, st_size=st.st_size,
                                   st_mtime_ns=st.st_mtime_ns, st_ctime_ns=clock)

        def digest():
            return checks.file_revision(path, lambda fr, en: en)

        with patch.object(checks.os, "fstat", return_value=sample(1)):
            self.assertEqual(digest(), "sha256:" + hashlib.sha256(b"test").hexdigest())
        for values in ([sample(1), sample(2)], [sample(1, st.st_ino + 1)]):
            with patch.object(checks.os, "fstat", side_effect=values), self.assertRaises(ValueError):
                digest()
        with patch.object(checks.os, "lstat", side_effect=[sample(1), sample(2)]), self.assertRaises(ValueError):
            digest()

    def test_no_device_link_or_oversize_evidence(self):
        path = self.project / "oversize"
        with path.open("wb") as stream:
            stream.truncate(checks.MAX_BYTES + 1)
        for f in (path, self.project, Path(os.devnull)):
            with self.assertRaises(ValueError):
                checks.file_revision(str(f), lambda fr, en: en)
        if os.name != "nt":
            path.unlink()
            path.symlink_to(CLI)
            with self.assertRaises(ValueError):
                checks.file_revision(path, lambda fr, en: en)

    def test_mcp_read_only_same_rules_and_no_paths(self):
        self.decision()
        self.session("aaabbbb1", "PRIVATE_TRANSCRIPT")
        (self.hub / "INDEX.md").unlink()
        args = dict(nom="limit", usage="modify", cible="staging")
        calls = [dict(method="tools/list", id=1)]
        for i, extra in enumerate([{}, dict(cible="production"), dict(cwd=str(self.home)),
                                   dict(evidence_file=str(CLI)), dict(nom="../limit"), dict(cible=[]),
                                   dict(origine_observee="ADR-18", cible_observee="staging", revision_observee="r1")]):
            calls.append(dict(method="tools/call", id=i+2,
                              params=dict(name="memoire_verifier", arguments=dict(args, **extra))))
        raw = self.mem("mcp", inp="".join(json.dumps(x) + "\n" for x in calls))
        self.assertFalse((self.hub / "INDEX.md").exists())
        self.assertNotIn("PRIVATE_TRANSCRIPT", raw)
        self.assertNotIn(str(self.home), raw)
        replies = [json.loads(line)["result"] for line in raw.splitlines()]
        tools = {t["name"]: t for t in replies[0]["tools"]}
        self.assertNotIn("memoire_reprise", tools)
        self.assertTrue(tools["memoire_verifier"]["annotations"]["readOnlyHint"])
        for index, level in ((1, "verify"), (2, "stop"), (7, "matched")):
            self.assertEqual(json.loads(replies[index]["content"][0]["text"])["level"], level)
        self.assertTrue(all(row["isError"] for row in replies[3:7]))


class UsageMatrix(unittest.TestCase):
    def test_normalization_preserves_existing_matching(self):
        for text in ("ThReShOlD", "Échéance", "À Noël", "Straße", "Résumé à 東京", "مرحبا", "Δοκιμή",
                     "".join(map(chr, range(0x2ff, 0x371)))):
            expected = "".join(c for c in unicodedata.normalize("NFKD", text.casefold()) if not unicodedata.combining(c))
            self.assertEqual(retrieval.normalize(text), expected)

    def test_uses_targets_reviews_and_observations(self):
        def english(fr, en):
            return en

        for state in ("verified", "unverified", "disputed", "retired", "expired", "changed", "invalid", "hypothesis"):
            q = dict(state=state, kind="decision", scope="staging", origin="ADR", source_revision="r1", memory_id="")
            if state == "hypothesis":
                q.update(kind=state, state="unverified")
            note = dict(qualification=q, stem="limit", text="Example", body="Rate: 200", path="limit.md")
            c = corrections.Catalog([note], english)
            for use in checks.USES:
                for target in ("", "staging", "production"):
                    for live, revision in (("", ""), ("staging", "r1"), ("staging", "r2"), ("other", "r1")):
                        with self.subTest(state=state, use=use, target=target, live=live, revision=revision):
                            row = checks.assess(c, note, use, target, live, revision, "ADR", "", {})
                            self.assertEqual(row["level"] == "context", use in ("explain", "test"))
                            self.assertEqual(row["level"] == "matched", use in ("modify", "publish", "delete")
                                             and state == "verified" and target == live == "staging" and revision == "r1")
