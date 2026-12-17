"""Resolve local, explicit references without editing old notes or transcripts."""
from collections import defaultdict
import re

from . import history

# Keep thread v1 compatible. Other devices receive a reference only, not the
# note's text, source or absolute path. A missing note never becomes a decision.
PREFIX = "@mem-decision:"
REFERENCE = re.compile(PREFIX + r"([a-f0-9]{32}):([a-f0-9]{64})")
LINKS = re.compile(r"\[\[([^\]|#\n]{1,120})(?:[|#][^\]\n]*)?\]\]")


def reference(memory):
    return PREFIX + memory["qualification"]["memory_id"] + ":" + history.digest(memory["text"])


def active(m):
    q = m["qualification"]
    return q["state"] in ("verified", "unverified") and q["kind"] != "hypothesis"


class Catalog:
    """One read-only project snapshot per command or request. No global fallback."""
    def __init__(self, memories, L):
        self.L = L
        self.names, self.ids = defaultdict(list), defaultdict(list)
        for m in memories:
            self.names[m["stem"].casefold()].append(m)
            uid = m["qualification"]["memory_id"]
            if uid:
                self.ids[uid].append(m)

    def unique(self, name):
        hits = self.names.get(name.casefold(), [])
        return hits[0] if len(hits) == 1 else None

    def identifiable(self, m):
        uid = m["qualification"]["memory_id"]
        return self.unique(m["stem"]) is not None and (not uid or len(self.ids[uid]) == 1)

    def current(self, uid):
        seen, expected = set(), None
        while uid and uid not in seen:
            seen.add(uid)
            hits = self.ids.get(uid, [])
            if len(hits) != 1 or not self.identifiable(hits[0]):
                break
            m = hits[0]
            q = m["qualification"]
            if active(m):
                if expected is not None and q["state"] != "verified" and history.digest(m["text"]) != expected:
                    break
                return m
            if q["state"] != "superseded":
                break
            uid, expected = q["replacement_id"], q["replacement_hash"]
        return None

    def notice(self, memory):
        """Names refer to the same store only. Never substitute a different file by name."""
        q = memory["qualification"]
        if q["state"] == "superseded":
            target = self.current(q["memory_id"])
            if target:
                return self.L("Remplacée par ", "Replaced by ") + target["stem"], target["path"]
            return self.L("Remplacement à vérifier", "Review replacement"), ""
        if q["memory_id"] and not self.identifiable(memory):
            return self.L("Identifiant en double", "Duplicate memory ID"), ""
        for link in LINKS.finditer(memory["body"]):
            stem = link[1].strip().removesuffix(".md")
            m = self.unique(stem)
            # Cross-project links and spelling errors already have their own audit.
            if not m and stem.casefold() not in self.names:
                continue
            if not m or not self.identifiable(m) or not active(m):
                msg = self.L("Renvoi à vérifier ", "Review link ") + "[[" + stem + "]]"
                if m and m["qualification"]["state"] == "superseded":
                    current = self.current(m["qualification"]["memory_id"])
                    if current:
                        return msg + " → " + current["stem"], current["path"]
                return msg, ""
        return "", ""

    def resolve(self, value):
        hit = REFERENCE.fullmatch(value)
        current = self.current(hit[1]) if hit else None
        if current:
            q = current["qualification"]
            updated = q["memory_id"] != hit[1]
            changed = not updated and history.digest(current["text"]) != hit[2]
            if (q["kind"] == "decision" and not self.notice(current)[0]
                    and (not changed or q["state"] == "verified")):
                label = self.L("vérifiée", "verified") if q["state"] == "verified" else self.L("non vérifiée", "unverified")
                return "[%s · %s] %s" % (current["stem"], label, current["claim"])
        return self.L("Décision à vérifier avant action", "Review decision before action")

    def resolve_thread(self, data):
        # Operate on a copy. Preserve the original checkpoint on disk for history and sync.
        updates = []
        for event in data["updates"]:
            fields = event["fields"]
            raw = fields.get("decision", "")
            if raw.startswith(PREFIX):
                fields = dict(fields, decision=self.resolve(raw))
            updates.append(dict(event, fields=fields))
        return dict(data, updates=updates)
