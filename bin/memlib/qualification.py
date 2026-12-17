"""Optional review metadata in Markdown, no database and no implicit validation.

Only string scalars at the top level and directly under metadata are managed.
Edit individual lines so unrelated mappings, lists and comments survive a write.
"""
from datetime import date
import hashlib
import json
import re

KINDS = ("observation", "hypothesis", "decision")
STATES = ("unverified", "verified", "disputed", "retired", "superseded")
PROVENANCE = ("scope", "origin", "source_revision")
_PUBLIC = ("kind", "state", "source", "verified_on", "expires", "replacement", "memory_id",
           "replacement_id", "replacement_hash") + PROVENANCE
_ROOT = ("name", "title", "description")
_FIELDS = _ROOT + ("type", "author", "auteur", "date") + _PUBLIC + ("verified_hash",)
# Unprefixed scope, origin and source_revision may already belong to other tools.
_DISK_NAMES = {key: "mem_" + key if key in PROVENANCE else key for key in _FIELDS}
_FROM_DISK = {name: key for key, name in _DISK_NAMES.items()}
_SIGNED = _ROOT + ("type", "kind", "source", "verified_on", "expires")
_START = re.compile(r"^\ufeff?---[ \t]*\r?\n")
_END = re.compile(r"^---[ \t]*\r?(?:\n|$)", re.M)
_KEY = re.compile(r"^( *)([a-z_]+) *: *(.*)$")
_UNSAFE = re.compile(r"[\x00-\x1f\x7f-\x9f\ud800-\udfff\u2028\u2029]")
_UUID = re.compile("[0-9a-f]{32}")


def _scalar(raw):
    if raw.startswith('"'):
        try:
            value, end = json.JSONDecoder().raw_decode(raw)
            if not raw[end:].strip() or raw[end:].lstrip().startswith("#"):
                return value
        except ValueError:
            pass
    elif raw.startswith("'"):
        match = re.fullmatch(r"'((?:[^']|'')*)' *(?:#.*)?", raw)
        if match:
            return match[1].replace("''", "'")
    return raw.partition(" #")[0].strip()


def _scan(text):
    start = _START.match(text)
    end = _END.search(text, start.end()) if start else None
    if not end:
        return {}, text, [], {}
    lines = text[start.end():end.start()].splitlines()
    meta, slots = {}, {}
    child = previous = None
    for index, line in enumerate(lines):
        if not line.strip() or line.lstrip().startswith("#"):
            continue
        indent = len(line) - len(line.lstrip(" "))
        if previous is not None and indent > previous:
            # Replacing a parent of a nested value would corrupt the mapping.
            meta["_ambiguous"] = True
        previous = None
        if not indent:
            child = None
        elif child is None:
            continue
        elif child == 0:
            child = indent
        elif child != indent:
            continue
        found = _KEY.match(line)
        if not found:
            continue
        key, raw = found[2], found[3]
        if not indent and key == "metadata":
            if raw and not raw.startswith("#"):
                meta["_ambiguous"] = True
            child = 0
        elif key not in _FROM_DISK:
            continue
        else:
            key = _FROM_DISK[key]
            if key in PROVENANCE and raw.startswith(("|", ">", "[", "{", "&", "*", "!")):
                meta["_ambiguous"] = True
        if key in slots:
            meta["_ambiguous"] = True
        slots[key] = index
        if key != "metadata":
            previous = indent
            value = _scalar(raw)
            if re.search(r"[\ud800-\udfff]", value):
                meta["_ambiguous"] = True
                value = value.encode("utf-8", "replace").decode("utf-8")
            meta[key] = value
    return meta, text[end.end():], lines, slots


def split(text):
    """Read managed scalars and body. A plain Markdown document needs no header."""
    meta, body, _, _ = _scan(text)
    return meta, body.lstrip("\r\n") if _START.match(text) else body


def _fingerprint(meta, body):
    # Include the human-readable summary (what agents actually read at startup).
    values = [meta.get(key, "") for key in _SIGNED]
    values.append(body.replace("\r\n", "\n").lstrip("\n"))
    # Keep the exact 2.4 payload when absent. Never retry a mismatched digest
    # without these fields, since that would allow adding unsigned evidence.
    if any(meta.get(key) for key in PROVENANCE):
        values.extend(meta.get(key, "") for key in PROVENANCE)
    return hashlib.sha256(json.dumps(values, ensure_ascii=True).encode("ascii")).hexdigest()


def _validate(meta, L):
    if meta.get("_ambiguous") or any(_UNSAFE.search(meta.get(k, "")) for k in _PUBLIC):
        raise ValueError(L("Champs ambigus ou caractères interdits.", "Ambiguous fields or invalid characters."))
    state = meta.get("state") or "unverified"
    if state not in STATES or (meta.get("kind") and meta["kind"] not in KINDS):
        raise ValueError(L("Nature ou état inconnu.", "Unknown kind or state."))
    for key in PROVENANCE:
        value = meta.get(key, "")
        if len(value) > 120 or value.strip() != value or not value.isprintable():
            raise ValueError(L("120 caractères imprimables au maximum, sans espaces aux extrémités pour ",
                               "Max 120 printable characters with no surrounding spaces for ") + key)
    revision = meta.get("source_revision", "")
    if revision.lower().startswith("sha256:") and not re.fullmatch("sha256:[a-f0-9]{64}", revision, re.I):
        raise ValueError(L("Empreinte SHA-256 invalide.", "Invalid SHA-256 digest."))
    for key in ("verified_on", "expires"):
        if meta.get(key):
            try:
                value = date.fromisoformat(meta[key])
                if value.isoformat() != meta[key] or (key == "verified_on" and value > date.today()):
                    raise ValueError
            except ValueError:
                raise ValueError(L("Date invalide pour ", "Invalid date for ") + key) from None
    if state == "verified":
        if meta.get("kind") == "hypothesis" or not meta.get("source", "").strip() or not meta.get("verified_on"):
            raise ValueError(L("La vérification demande une source datée et exclut les hypothèses.",
                               "Verification requires a dated source and excludes hypotheses."))
    for key in ("memory_id", "replacement_id"):
        if meta.get(key) and not _UUID.fullmatch(meta[key]):
            raise ValueError(L("Identifiant de mémoire invalide.", "Invalid memory ID."))
    revision = meta.get("replacement_hash")
    if revision and (not meta.get("replacement_id") or not re.fullmatch(r"[a-f0-9]{64}", revision)):
        raise ValueError(L("Version de remplacement invalide.", "Invalid replacement revision."))
    target = meta.get("replacement", "")
    if (state == "superseded") != bool(target) or (meta.get("replacement_id") and not target) or (
            target and (target.startswith(".") or re.search(r'[\\/:*?"<>|]', target))):
        raise ValueError(L("Nom de remplacement manquant ou invalide.", "Missing or invalid replacement name."))


def _english(fr, en):
    return en


def inspect(text, parsed=None):
    """Expose the effective state, never trust a copied verification on edited content."""
    meta, body = parsed if parsed is not None else split(text)
    result = {k: meta.get(k, "") for k in _PUBLIC}
    result["state"] = result["state"] or "unverified"
    try:
        _validate(meta, _english)
    except ValueError:
        return dict.fromkeys(_PUBLIC, "") | {"state": "invalid"}
    if result["state"] in ("verified", "unverified"):
        if result["expires"] and result["expires"] <= date.today().isoformat():
            result["state"] = "expired"
        elif result["state"] == "verified" and meta.get("verified_hash") != _fingerprint(meta, body):
            result["state"] = "changed"
    return result


def _format(key, value):
    if key not in ("description", "source", "title") + PROVENANCE and re.fullmatch(r"[\w][\w.-]*", value):
        return _DISK_NAMES[key] + ": " + value
    return _DISK_NAMES[key] + ": " + json.dumps(value, ensure_ascii=False)


def render(original, fields, body=None, L=_english):
    """Patch managed fields. Empty strings remove a field.

    Changing the source drops inherited origin and revision. Changing the
    origin drops the inherited revision. Explicit values take precedence.
    """
    meta, tail, lines, slots = _scan(original)
    changes = dict(fields)
    if any(k not in _FIELDS or k == "verified_hash" or not isinstance(v, str) or _UNSAFE.search(v)
           for k, v in changes.items()):
        raise ValueError(L("Champ de mémoire invalide.", "Invalid memory field."))
    for key, other in (("auteur", "author"), ("author", "auteur")):
        if key in changes and other in meta and key not in meta:
            changes[other] = changes.pop(key)
    source_changed = "source" in changes and changes["source"] != meta.get("source", "")
    if source_changed:
        changes.setdefault("origin", "")
    if source_changed or ("origin" in changes and changes["origin"] != meta.get("origin", "")):
        changes.setdefault("source_revision", "")
    if body is not None:
        tail = "\n" + body.rstrip("\n") + "\n"
    if changes.get("state") == "verified":
        changes["verified_on"] = changes.get("verified_on") or date.today().isoformat()
        changes["verified_hash"] = _fingerprint({**meta, **changes}, tail)
    elif "state" in changes:
        changes.update(verified_on="", verified_hash="")
    if "state" in changes and changes["state"] != "superseded":
        changes.update(replacement="", replacement_id="", replacement_hash="")
    _validate({**meta, **changes}, L)

    # Insert children immediately below their parent, before any unrelated nesting.
    pad = "  "
    if "metadata" in slots:
        for line in lines[slots["metadata"] + 1:]:
            if line.strip() and not line.lstrip().startswith("#"):
                pad = re.match(" *", line)[0] or pad
                break
    root, children = [], []
    for key in _FIELDS:
        if key not in changes:
            continue
        value = changes[key]
        if key in slots:
            index = slots[key]
            match = _KEY.match(lines[index])
            if match[3].startswith(("|", ">", "[", "{")):
                raise ValueError(L("Champ complexe à modifier manuellement.", "Cannot safely edit a complex field."))
            if value != meta[key] or not value:
                lines[index] = match[1] + _format(key, value) if value else None
        elif value:
            if key in _ROOT:
                root.append(_format(key, value))
            else:
                children.append(pad + _format(key, value))
    if children:
        if "metadata" in slots:
            index = slots["metadata"] + 1
            lines[index:index] = children
        else:
            lines.extend(["metadata:", *children])
    header = "\n".join(line for line in root + lines if line is not None)
    return "---\n" + header + "\n---\n" + tail
