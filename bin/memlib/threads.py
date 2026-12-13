"""Explicit work threads. Only store source references and deliberate checkpoints."""
import hashlib
import json
import re
import time
from pathlib import Path

FIELDS = {
    "goal": ("Objectif", "Goal"),
    "decision": ("Décisions", "Decisions"),
    "done": ("Terminé", "Completed"),
    "doing": ("En cours", "In progress"),
    "files": ("Fichiers", "Files"),
    "next": ("Prochaine étape", "Next step"),
    "blocker": ("Blocages", "Blockers"),
    "note": ("Note", "Note"),
}
STATUS = {"active": ("En cours", "Active"), "waiting": ("En attente", "Waiting"), "done": ("Terminé", "Done")}


def folder(hub, root):
    key = hashlib.sha256(root.encode()).hexdigest()
    return Path(hub) / "threads" / key


def records(hub, root=None):
    paths = folder(hub, root).glob("*.json") if root else (Path(hub) / "threads").glob("*/*.json")
    for path in paths:
        try:
            data = json.loads(path.read_text(encoding="utf8"))
            if (data.get("version") == 1 and (not root or data["root"] == root)
                    and data["status"] in STATUS and data["updates"] and data["name"] == path.stem):
                yield data
        except (ValueError, KeyError, OSError, TypeError, AttributeError):
            continue


def linked(records, sid):
    return next((r for r in records if any(s["id"] == sid for s in r["sessions"])), None)


def update(hub, root, name, links, fields, status, author, source, write, L):
    if not re.fullmatch(r"[a-z0-9][a-z0-9_-]{0,63}", name):
        raise ValueError(L("Nom attendu en minuscules sans espaces.", "Use a lowercase name without spaces."))
    path = folder(hub, root) / (name + ".json")
    existing = list(records(hub, root))
    data = next((x for x in existing if x["name"] == name), None)
    if not data:
        if path.exists():
            raise ValueError(L("Fil illisible, écriture annulée.", "Cannot read thread, write cancelled."))
        data = dict(version=1, name=name, root=root, status="active", sessions=[], updates=[])
    for ref in links:
        other = linked(existing, ref["id"])
        if other and other["name"] != name:
            raise ValueError(L("Session déjà liée à ", "Session already linked to ") + other["name"])
        if ref["id"] not in {s["id"] for s in data["sessions"]}:
            data["sessions"].append({k: ref[k] for k in ("id", "agent", "title", "last")})
    if source and not any(s["id"] == source for s in data["sessions"]):
        raise ValueError(L("Source hors du fil.", "Source is not in this thread."))
    data["status"] = status or data["status"]
    data["updates"].append(dict(ts=time.time(), agent=author, source=source, fields=fields, status=data["status"]))
    write(str(path), json.dumps(data, ensure_ascii=False, indent=2) + "\n", 0o600)
    return data


def summary(record):
    """Latest state fields replace one another. Keep cumulative decisions, results and files."""
    rows = {}
    for event in record["updates"]:
        for key, value in event["fields"].items():
            if key not in FIELDS:
                continue
            if key not in ("decision", "done", "files"):
                rows[key] = []
            if value and value != "-":
                rows.setdefault(key, []).append(dict(value=value, source=event["source"], agent=event["agent"], ts=event["ts"]))
            elif value == "-":
                rows[key] = []
    return rows


def extract(users, answers):
    """Best-effort summary for unnamed work. Extract labels instead of inferring decisions."""
    fields = {}
    if users:
        fields["goal"] = users[0][1]
    labels = {
        "decision": "décisions?|decisions?|choix",
        "done": "fait|terminé|réalisé|done|completed",
        "doing": "travail en cours|en cours|in progress|working on",
        "next": "prochaine étape|suite|next steps?|next|ensuite",
        "blocker": "points? bloquants?|blocages?|blockers?|blocked by",
        "files": "fichiers(?: concernés)?|files(?: changed)?",
    }
    files = []
    for _, text in answers[-6:]:
        for line in text.splitlines():
            line = line.strip(" -*#").replace("**", "")
            if not line or len(line) > 1800:
                continue
            for key, pattern in labels.items():
                found = re.match(r"(?:" + pattern + r")s*:s*(.+)", line, re.I)
                if found:
                    fields[key] = found[1]
            for f in re.findall(r"`([w./-]{1,130}.(?:py|js|ts|css|html|md|rs|go|json|ya?ml))`", line):
                if f not in files:
                    files.append(f)
    if files:
        fields.setdefault("files", ", ".join(files[:8]))
    return fields
