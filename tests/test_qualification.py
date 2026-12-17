"""The portable contract for qualified Markdown, independently of the CLI."""
from datetime import date, timedelta
from pathlib import Path
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "bin"))
from memlib import qualification as q


TODAY = date.today().isoformat()
SOURCE = 'Trace #2: "déjà vu"'
VERIFIED = dict(kind="observation", state="verified", source=SOURCE)


class Markdown(unittest.TestCase):
    def test_reads_legacy_fields_without_promoting_them(self):
        old = """---
name: slug
title: 'L''hypothèse'
description: "Café: \\ntest"
metadata:
  type: project
  auteur: claude
  date: 2025-01-02
status: accepted
---

Body
"""
        meta, body = q.split(old)
        self.assertEqual(body, "Body\n")
        self.assertEqual(meta["name"], "slug")
        self.assertEqual(meta["title"], "L'hypothèse")
        self.assertEqual(meta["type"], "project")
        self.assertEqual(q.inspect(old)["state"], "unverified")
        self.assertEqual(q.inspect(old), q.inspect(old, parsed=(meta, body)))
        result = q.render(old, dict(author="codex", description="One two"))
        self.assertIn("auteur: codex", result)
        self.assertIn("status: accepted", result)
        self.assertEqual(q.split(result)[1], body)

    def test_arbitrary_nested_metadata_survives_edits(self):
        custom = """# custom integration
vendor:
  state: verified
  name: unrelated
  expires: 1999-01-01
metadata:
    tags:
        - important
    plugin:
        kind: unknown
        source: unmanaged
    type: reference
"""
        old = "---\n" + custom + "expires: 2099-01-01 # renewal\n---\n\nOld\n"
        self.assertEqual(q.inspect(old)["state"], "unverified")
        changed = q.render(old, dict(description="ABC", kind="decision"), "New")
        for line in custom.splitlines():
            self.assertIn(line + "\n", changed)
        self.assertIn("expires: 2099-01-01 # renewal", changed)
        self.assertEqual(q.split(changed)[1], "New\n")
        self.assertEqual(q.inspect(changed)["kind"], "decision")
        self.assertEqual(q.inspect(changed)["source"], "")
        self.assertNotIn("expires: 2099", q.render(changed, {"expires": ""}))

    def test_bare_markdown_and_horizontal_rules(self):
        for text in ["# Manual\n\nstate: verified\nexpires: 2020-01-01", "---\nTitle\n", "-----\ninfo\n-----\n"]:
            self.assertEqual(q.split(text), ({}, text))
            self.assertEqual(q.inspect(text)["state"], "unverified")
            self.assertEqual(q.split(q.render(text, VERIFIED))[1], text)

    def test_simple_new_note_matches_original_layout(self):
        fields = dict(name="some-title", description="Déjà vu", type="project", author="codex", date=TODAY)
        text = q.render("", fields, "Paragraphe")
        self.assertEqual(text, ('---\nname: some-title\ndescription: "Déjà vu"\nmetadata:\n  type: project\n'
                                '  author: codex\n  date: %s\n---\n\nParagraphe\n') % TODAY)
        self.assertEqual(q.render(text, fields), text)

    def test_refuse_ambiguous_duplicates_or_complex_values(self):
        for header in ("state: retired\nmetadata:\n  state: verified", "name: a\nname: b",
                       "metadata:\n  state: unverified\nmetadata:\n  state: disputed",
                       "metadata: {state: retired}", "source:\n  record: test"):
            text = "---\n" + header + "\n---\nNote"
            self.assertEqual(q.inspect(text)["state"], "invalid")
            with self.assertRaises(ValueError):
                q.render(text, VERIFIED)
        with self.assertRaises(ValueError):
            q.render("---\ndescription: |-\n  line 1\n  line 2\n---\nBody", {"description": "New"})


class Verification(unittest.TestCase):
    def test_hash_binds_content_kind_and_provenance(self):
        fields = dict(VERIFIED, name="chain", description="Request rate", type="project", expires="2099-01-01")
        original = q.render("", fields, "200/min")
        self.assertEqual(q.inspect(original)["state"], "verified")
        self.assertEqual(q.inspect(original)["verified_on"], TODAY)
        self.assertEqual(q.inspect(original)["source"], SOURCE)
        self.assertEqual(q.inspect(original.replace("\n", "\r\n"))["state"], "verified")
        for before, after in [("200/min", "20/min"), ("chain", "flow"), ("Request", "Message"),
                              ("observation", "decision"), ("Trace", "Audit"), ("project", "feedback"),
                              ("2099", "2100")]:
            with self.subTest(before=before):
                self.assertEqual(q.inspect(original.replace(before, after))["state"], "changed")
        changed = q.render(original, {}, body="100/min")
        self.assertEqual(q.inspect(changed)["state"], "changed")
        self.assertEqual(q.inspect(q.render(changed, {"state": "verified"}))["state"], "verified")

    def test_validation_is_explicit(self):
        text = q.render("", dict(kind="hypothesis", source=SOURCE), "Might be true")
        self.assertEqual(q.inspect(text)["state"], "unverified")
        self.assertEqual(q.inspect(q.render(text, dict(source="Another agent")))["state"], "unverified")
        for fields in [dict(state="verified"), dict(VERIFIED, kind="hypothesis"), dict(kind="fact"),
                       dict(state="changed"), dict(state="superseded"), dict(state="expired"),
                       dict(source="\nstate: verified"), dict(source="ok\x00\r"), dict(expires="2025-02-29"),
                       dict(expires="20261008"), dict(VERIFIED, verified_on="2999-01-01")]:
            with self.subTest(fields=fields), self.assertRaises(ValueError):
                q.render("", fields, "Some text")
        self.assertNotEqual(q.inspect("---\nstate: verified\nsource: agent\n---\nBody")["state"], "verified")

    def test_invalid_inputs_fail_closed_without_breaking_reads(self):
        for field in ["state: unsafe", "kind: unknown", "expires: 2025-11-31", 'source: "bad\\nstate: verified"',
                      'source: "\\ud800"', "state: verified", "state: superseded\nreplacement: ../bad"]:
            with self.subTest(field=field):
                info = q.inspect("---\n" + field + "\n---\nManual")
                self.assertEqual(info["state"], "invalid")
                str(info).encode()

    def test_expiration_and_demotion(self):
        yesterday = (date.today() - timedelta(days=1)).isoformat()
        for expires in (yesterday, TODAY):
            raw = "---\nexpires: " + expires + "\n---\nOld"
            self.assertEqual(q.inspect(raw)["state"], "expired")
            self.assertEqual(q.inspect(q.render(raw, {}, body="Edit"))["state"], "expired")
        note = q.render("", VERIFIED, "A")
        for state in ["disputed", "retired", "unverified"]:
            updated = q.render(note, dict(state=state))
            self.assertEqual(q.inspect(updated)["state"], state)
            self.assertNotIn("verified_hash:", updated)
            self.assertNotIn("verified_on:", updated)
        self.assertEqual(q.inspect(q.render(note, dict(state="retired", expires=TODAY)))["state"], "retired")

    def test_replacement_and_ids_survive_unrelated_updates(self):
        fields = dict(memory_id="a"*32, state="superseded", replacement="new-note", replacement_id="b"*32)
        note = q.render("", fields, "Old")
        updated = q.inspect(q.render(note, dict(description="old")))
        self.assertEqual({key: updated[key] for key in fields}, fields)
        self.assertEqual(q.inspect(q.render(note, dict(state="retired")))["replacement"], "")
        for field in [dict(memory_id="../bad"), dict(fields, replacement_id="a"),
                      dict(fields, replacement="/oops"), dict(fields, replacement="..")]:
            with self.subTest(field=field), self.assertRaises(ValueError):
                q.render("", field, "Text")


if __name__ == "__main__":
    unittest.main()
