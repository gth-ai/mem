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
EVIDENCE = dict(scope="production #2", origin="docs:limites", source_revision="sha256:" + "a1" * 32)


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
    def test_v24_hash_and_third_party_keys_remain_intact(self):
        # Fixed digest produced by 2.4, including the exact body and newlines.
        note = """---
name: old
description: "Déjà vu"
metadata:
  type: project
  kind: observation
  state: verified
  source: "Doc #1"
  verified_on: 2024-02-07
  expires: 2099-01-01
  verified_hash: baade5a3e7ee62de2fd9c10651b2758cb49ddd46e85fa3c59b0b2a73719312b4
---

Body
"""
        self.assertEqual(q.inspect(note)["state"], "verified")
        self.assertEqual(q.render(note, dict(state="verified", verified_on="2024-02-07")), note)
        custom = "scope: local\norigin: git\nmetadata:\n  scope: [a, b]\n  origin:\n    kind: other\n  source_revision: abc"
        note = note.replace("metadata:", custom)
        self.assertEqual(q.inspect(note)["state"], "verified")
        for key in EVIDENCE:
            self.assertEqual(q.inspect(note)[key], "")
        updated = q.render(note, EVIDENCE)
        self.assertEqual(q.inspect(updated)["state"], "changed")
        for line in custom.splitlines():
            self.assertIn(line + "\n", updated)
        self.assertEqual(q.render(updated, dict.fromkeys(EVIDENCE, "")), note)

    def test_optional_evidence_is_signed_even_when_only_one_field_is_set(self):
        for key, value in EVIDENCE.items():
            with self.subTest(key=key):
                note = q.render("", {**VERIFIED, key: value}, "Body")
                self.assertIn('  mem_' + key + ': "' + value + '"\n', note)
                self.assertEqual(q.inspect(note)["state"], "verified")
                self.assertEqual(q.inspect(note)[key], value)
                self.assertEqual(q.render(note, {key: value}), note)
                edited = note.replace(value, "different")
                removed = note.replace('  mem_' + key + ': "' + value + '"\n', "")
                for text in (edited, removed, q.render(note, {key: ""})):
                    self.assertEqual(q.inspect(text)["state"], "changed")
                self.assertEqual(q.inspect(q.render(removed, dict(state="verified")))["state"], "verified")

    def test_evidence_validation(self):
        for key in EVIDENCE:
            value = "é" * 120
            self.assertEqual(q.inspect(q.render("", {key: value}))[key], value)
            for bad in [value + "é", " leading", "trailing ", " ", "a\tb", "a\nb", "a\u200bb", 42, ["a"]]:
                with self.subTest(key=key, bad=bad), self.assertRaises(ValueError):
                    q.render("", {key: bad})
            for raw in ('"' + value + 'é"', "[x]", "{item: other}", "a\nmem_" + key + ": b"):
                text = "---\nmem_" + key + ": " + raw + "\n---\n"
                with self.subTest(key=key, raw=raw):
                    info = q.inspect(text)
                    self.assertEqual(info["state"], "invalid")
                    self.assertEqual(info[key], "")
                    with self.assertRaises(ValueError):
                        q.render(text, dict(kind="observation"))
        for bad in ("sha256:", "sha256:abc", "sha256:" + "z" * 64):
            with self.subTest(revision=bad), self.assertRaises(ValueError):
                q.render("", {"source_revision": bad})

    def test_changing_source_drops_inherited_evidence(self):
        note = q.render("", {**VERIFIED, **EVIDENCE}, "Body")
        self.assertEqual(q.inspect(note)["state"], "verified")
        for changes, origin in [({"source": "New document"}, ""), ({"origin": "doc:b"}, "doc:b")]:
            updated = q.inspect(q.render(note, changes))
            self.assertEqual(updated["state"], "changed")
            self.assertEqual(updated["scope"], EVIDENCE["scope"])
            self.assertEqual(updated["origin"], origin)
            self.assertEqual(updated["source_revision"], "")
        verified = q.inspect(q.render(note, dict(source="Another", state="verified")))
        self.assertEqual(verified["state"], "verified")
        self.assertEqual(verified["source_revision"], "")
        new = dict(source="Another", origin="new", source_revision="v2", state="verified")
        verified = q.inspect(q.render(note, new))
        self.assertEqual({k: verified[k] for k in new}, new)
        same = q.inspect(q.render(note, dict(source=SOURCE, origin=EVIDENCE["origin"])))
        self.assertEqual(same, q.inspect(note))

    def test_explicit_revision_survives_source_change_and_review(self):
        note = q.render("", {**VERIFIED, **EVIDENCE}, "Body")
        changed = q.render(note, dict(source="New mirror", source_revision=EVIDENCE["source_revision"]))
        self.assertEqual(q.inspect(changed)["state"], "changed")
        self.assertEqual(q.inspect(changed)["origin"], "")
        for state in ("disputed", "unverified", "verified"):
            changed = q.render(changed, dict(state=state))
            info = q.inspect(changed)
            self.assertEqual(info["state"], state)
            self.assertEqual(info["source_revision"], EVIDENCE["source_revision"])
            self.assertEqual(info["verified_on"], TODAY if state == "verified" else "")
        changed = q.render(changed, dict(source_revision="v2"))
        self.assertEqual(q.inspect(changed)["state"], "changed")
        self.assertEqual(q.inspect(q.render(changed, dict(state="verified")))["state"], "verified")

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
