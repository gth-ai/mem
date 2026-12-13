"""Immutable local versions of managed Markdown files. No remote storage."""
import difflib
import hashlib
import json
from pathlib import Path
import re
import time


def digest(value):
    return hashlib.sha256(value.encode("utf8")).hexdigest()


def directory(hub, path):
    return Path(hub) / "history" / digest(str(Path(path).resolve()))


def history(hub, path):
    result = []
    for f in sorted(directory(hub, path).glob("*.json"), reverse=True):
        if f.is_symlink() or not re.fullmatch(r"\d+-[0-9a-f]{12}", f.stem):
            continue
        try:
            r = json.loads(f.read_text(encoding="utf8"))
            if r["id"] != f.stem or digest(r["text"]) != r["sha256"]:
                continue
            result.append(r)
        except (ValueError, OSError, AttributeError, KeyError, TypeError):
            continue
    return result


def snapshot(hub, path, title, reason, writer):
    text = Path(path).read_text(encoding="utf8")
    previous = history(hub, path)
    if previous and previous[0]["text"] == text and previous[0]["title"] == title:
        return previous[0]["id"]
    sha = digest(text)
    sid = "%d-%s" % (time.time_ns(), sha[:12])
    record = dict(id=sid, sha256=sha, title=title, text=text, ts=time.time(), reason=reason)
    writer(str(directory(hub, path) / (sid + ".json")), json.dumps(record, ensure_ascii=False) + "\n", 0o600)
    return sid


def compare(items, left, right, current, redact):
    src = next((r["text"] for r in items if r["id"] == left), None)
    dst = next((r["text"] for r in items if r["id"] == right), None) if right else current
    if src is None or dst is None:
        return None
    return "\n".join(difflib.unified_diff(redact(src).splitlines(), redact(dst).splitlines(),
                                           fromfile=left, tofile=right or "current", lineterm=""))
