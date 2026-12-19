"""No browser, network, real note or real home is involved."""
import json
from test_mem import Sandbox


class AsideSharing(Sandbox):
    def setUp(self):
        super().setUp()
        self.memories.mkdir()
        self.note = self.memories / "shared.md"
        self.note.write_text("---\nname: metadata-private\n---\nVisible line\nprivate line\n", encoding="utf8")
        (self.memories / "hidden.md").write_text("private-note", encoding="utf8")

    def share(self):
        return json.loads(self.mem("aside", "share", "shared", "--excerpt", "Visible line"))["id"]

    def ask(self, name, args):
        req = dict(jsonrpc="2.0", id=1, method="tools/call", params=dict(name=name, arguments=args))
        output = self.mem("mcp", "--aside", inp=json.dumps(req) + "\n")
        self.assertNotIn("private", output)
        self.assertNotIn("shared.md", output)
        self.assertNotIn("project", output)
        result = json.loads(output)["result"]
        if result.get("isError"):
            return None
        return json.loads(result["content"][0]["text"])

    def test_default_deny_and_revoke(self):
        self.assertEqual(self.ask("mem_search", {"query": ""}), [])
        key = self.share()
        self.assertEqual(self.ask("mem_search", {"query": "visible"})[0]["id"], key)
        visible = self.ask("mem_read", {"id": key})
        self.assertEqual(visible["text"], "Visible line")
        self.assertEqual(set(visible), {"id", "text", "kind", "state"})
        self.assertEqual(self.ask("mem_search", {"query": "private"}), [])
        self.assertIsNone(self.ask("memoire_lire", {"nom": "hidden"}))
        self.assertIsNone(self.ask("mem_read", {"id": key, "path": "../hidden.md"}))
        self.assertIsNone(self.ask("mem_read", {"id": "../hidden.md"}))
        self.mem("aside", "revoke", key)
        self.assertIsNone(self.ask("mem_read", {"id": key}))

    def test_invalid_after_edit_or_removal(self):
        key = self.share()
        self.note.write_text("Visible line but edited", encoding="utf8")
        self.assertIsNone(self.ask("mem_read", {"id": key}))
        self.assertEqual(json.loads(self.mem("aside", "shares"))["shares"][0]["state"], "suspended")
        new = self.share()
        self.assertNotEqual(new, key)
        self.note.unlink()
        self.assertEqual(self.ask("mem_search", {"query": ""}), [])
        self.mem("aside", "revoke", new)

    def test_filters_body_and_state(self):
        for value in ("metadata-private", "invented"):
            self.mem("aside", "share", "shared", "--excerpt", value, code=1)
        for line in ("token=hidden-value", "https://example.test/?id=123", "a" * 901):
            self.note.write_text(line, encoding="utf8")
            self.mem("aside", "share", "shared", "--excerpt", line, code=1)
        self.note.write_text("---\nstate: disputed\n---\nVisible line\n", encoding="utf8")
        self.mem("aside", "share", "shared", "--excerpt", "Visible line", code=1)
        self.mem("mcp", "--aside", "--reprise", code=2)

    def test_catalog_and_no_text_persisted(self):
        self.share()
        data = (self.hub / ".cache/aside-shares.json").read_text(encoding="utf8")
        self.assertNotIn("Visible line", data)
        req = '{"jsonrpc":"2.0","id":1,"method":"tools/list"}\n'
        tools = json.loads(self.mem("mcp", "--aside", inp=req))["result"]["tools"]
        self.assertEqual([t["name"] for t in tools], ["mem_search", "mem_read"])
        self.assertTrue(all(t["annotations"]["readOnlyHint"] for t in tools))
        self.assertNotIn("mem_search", self.mem("mcp", inp=req))

    def test_capture_is_an_unverified_local_observation(self):
        args = ("aside", "capture", "--source", "docs.md:7", "--excerpt", "A new observation")
        data = json.loads(self.mem(*args))
        self.assertEqual(data["state"], "unverified")
        from pathlib import Path
        path = Path(data["path"])
        self.assertEqual(path.parent, self.memories)
        before = path.read_bytes()
        self.assertIn(b"Aside / docs.md:7", before)
        self.assertIn(b"observation", before)
        self.mem(*args, code=1)
        self.assertEqual(path.read_bytes(), before)
        self.assertEqual(self.ask("mem_search", {"query": ""}), [])

    def test_probe_exercises_reader_without_echoing_contents(self):
        self.assertFalse(json.loads(self.mem("aside", "probe"))["read"])
        self.share()
        data = json.loads(self.mem("aside", "probe"))
        self.assertEqual(data, {"server": "mem-aside", "search": True, "read": True})
