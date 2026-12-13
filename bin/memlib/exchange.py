"""Opt-in exchange through a trusted shared folder. Immutable revisions form a DAG.

Each device keeps its own last accepted revision. A write points to its parent(s),
so simultaneous offline pushes survive file replication as distinct heads.
"""
import json
import os
from pathlib import Path
import re
from .history import digest

MAX_SIZE = 4 * 1024 * 1024


def canonical(data):
    return json.dumps(data, sort_keys=True, ensure_ascii=False, separators=(",", ":"))


def valid_name(name):
    return bool(re.fullmatch(r"[a-z0-9][a-z0-9_-]{0,119}", name) and
                not re.fullmatch(r"con|prn|aux|nul|com\d|lpt\d|memory", name))


def revision(channel, key, data, parents):
    body = dict(schema=1, project=channel, key=key, content=data, parents=sorted(set(parents)))
    return digest(canonical(body)), body


def validate_thread(value):
    if not isinstance(value, dict) or set(value) != {"version", "name", "sessions", "updates", "status"}:
        return False
    from .threads import STATUS, FIELDS
    if value["version"] != 1 or value["status"] not in STATUS or not valid_name(value["name"]):
        return False
    if not isinstance(value["sessions"], list) or not isinstance(value["updates"], list) or not value["updates"]:
        return False
    ids = set()
    for ref in value["sessions"]:
        if (set(ref) != {"agent", "title", "id", "last"} or not isinstance(ref["last"], (int, float))
                or not all(isinstance(ref[k], str) for k in ("id", "agent", "title"))
                or not re.fullmatch(r"[a-zA-Z0-9._:-]+", ref["id"]) or ref["id"] in ids):
            return False
        ids.add(ref["id"])
    for note in value["updates"]:
        if (set(note) != {"ts", "agent", "source", "fields", "status"}
                or not isinstance(note["ts"], (float, int)) or not isinstance(note["agent"], str)
                or note["status"] not in STATUS or (note["source"] and note["source"] not in ids)
                or not isinstance(note["fields"], dict)
                or any(k not in FIELDS or not isinstance(v, str) for k, v in note["fields"].items())):
            return False
    return True


def validate(key, payload, redact):
    if key.startswith("m-"):
        if (not isinstance(payload, dict) or set(payload) != {"text", "title"}
                or any(not isinstance(v, str) or not v.strip() for v in payload.values())
                or any(ch in payload["title"] for ch in "\n\r")):
            raise ValueError("Invalid memory")
    elif not validate_thread(payload) or payload["name"] != key[2:]:
        raise ValueError("Invalid thread")
    if len(canonical(payload).encode()) > MAX_SIZE:
        raise ValueError("Item too large")
    if redact(canonical(payload)) != canonical(payload):
        raise ValueError("Possible secret / secret potentiel")
    if key.startswith("m-") and any(redact(v) != v for v in payload.values()):
        raise ValueError("Possible secret / secret potentiel")


def inspect(channel, key, folder, link, redact):
    """Validate every revision and stop on partial replication or a modified snapshot."""
    versions = {}
    for file in folder.glob("*.json"):
        if (link(file) or not file.is_file() or not re.fullmatch("[a-f0-9]{64}", file.stem)
                or file.stat().st_size > 2 * MAX_SIZE):
            raise ValueError("Invalid shared file: " + file.name)
        body = json.loads(file.read_text(encoding="utf8"))
        parents = body["parents"]
        if not isinstance(parents, list) or not all(isinstance(p, str) for p in parents):
            raise ValueError("Invalid revision")
        rev, expected = revision(channel, key, body["content"], parents)
        if body != expected or rev != file.stem:
            raise ValueError("Invalid revision: " + file.name)
        validate(key, body["content"], redact)
        versions[rev] = body
    parents = {p for v in versions.values() for p in v["parents"]}
    if parents - versions.keys():
        raise ValueError("Incomplete exchange, wait for replication")
    return versions, sorted(versions.keys() - parents)


def plan(key, local, base, versions, heads, choice):
    """Return an action and the chosen payload. Planning never writes to disk."""
    if base and base not in versions:
        raise ValueError("Missing base revision: " + key)
    if not heads and local is None:
        raise ValueError("Missing item: " + key)
    if not heads:
        return "push", local
    shared = versions[heads[0]]["content"]
    if all(versions[h]["content"] == shared for h in heads):
        if local == shared:
            return ("same" if len(heads) == 1 else "merge"), local
        if local is None or (base and versions[base]["content"] == local):
            return ("pull" if len(heads) == 1 else "merge"), shared
        if base and base in heads and len(heads) == 1:
            return "push", local
    if choice:
        if choice == "local" and local is not None:
            return "merge", local
        selected = [h for h in heads if len(choice) >= 8 and h.startswith(choice)]
        if len(selected) != 1:
            raise ValueError("Unknown or ambiguous conflict resolution")
        return "merge", versions[selected[0]]["content"]
    return "conflict", None


def sync(args, hub, root, read, write, atomic, link, redact, L):
    channel = args.project
    if not valid_name(channel):
        raise ValueError(L("Nom de projet invalide.", "Invalid project name."))
    directory = Path(args.folder).expanduser().absolute()
    if link(directory) or not directory.is_dir():
        raise ValueError(L("Dossier partagé absent ou lié.", "Missing or linked shared directory."))
    folder = directory / ".mem-v2" / channel
    if link(folder.parent) or link(folder) or folder.resolve() == Path(hub).resolve() or Path(hub).resolve() in folder.resolve().parents:
        raise ValueError("Invalid exchange path")
    keys = {"m-" + n for n in args.only} | {"t-" + n for n in args.thread}
    if args.all_memories:
        keys.update("m-" + n for n in args.names)
        keys.update(p.name for p in folder.glob("m-*"))
    if not keys or (args.resolve and len(keys) != 1):
        raise ValueError(L("Sélection vide ou ambiguë.", "Empty or ambiguous selection."))
    identity = digest(canonical([root, str(folder.resolve())]))
    state_path = Path(hub) / "sync-state" / (identity + ".json")
    state = json.loads(state_path.read_text(encoding="utf8")) if state_path.exists() else {}
    changes = []
    conflict = False
    for key in sorted(keys):
        dest = folder / key
        if not valid_name(key[2:]) or link(dest) or (dest.exists() and not dest.is_dir()):
            raise ValueError("Invalid item: " + key)
        local = read(key)
        if local is not None:
            validate(key, local, redact)
        try:
            versions, heads = inspect(channel, key, dest, link, redact)
            action, data = plan(key, local, state.get(key), versions, heads, args.resolve)
        except (TypeError, AttributeError, KeyError, IndexError) as e:
            raise ValueError("Invalid exchange: " + key) from e
        print("%-9s %s  %s" % (action, key, " ".join(h[:12] for h in heads)))
        if action == "conflict":
            conflict = True
            print(L("Versions conservées. Choisir --resolve local ou un identifiant.", "Both copies retained. Choose --resolve local or a revision id."))
        changes.append((action, key, dest, data, heads, local))
    if conflict:
        return 2
    if not args.apply:
        print(L("Aperçu. Ajouter --apply pour synchroniser.", "Preview. Add --apply to sync."))
        return 0
    for action, key, dest, data, heads, before in changes:
        if read(key) != before:
            raise ValueError("Changed locally: " + key)
        if action in ("push", "merge"):
            rev, record = revision(channel, key, data, heads)
            atomic(str(dest / (rev + ".json")), canonical(record) + "\n", 0o600)
        else:
            rev = heads[0]
        if action in ("pull", "merge") and data != before:
            write(key, data)
        state[key] = rev
        atomic(str(state_path), canonical(state) + "\n", 0o600)
    return 0
