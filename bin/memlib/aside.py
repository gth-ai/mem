"""On-demand local Aside CLI. No startup hooks, history capture or transcript cache."""
from collections import Counter
from datetime import datetime
import json
import os
from pathlib import Path
import re
import selectors
import subprocess
import threading
import time
import unicodedata


_MAX_BYTES = 1024 * 1024
_SLOTS = threading.BoundedSemaphore(2)
_ID = re.compile(r"[A-Za-z0-9][A-Za-z0-9_-]{0,127}")
_SECRET = re.compile(
    r"(?i)(?:\b(?:passw(?:or)?d|mot de passe|(?:api|private)[-_ ]?key|password|secret|"
    r"token|bearer|authorization|cookie|session[_-]?id)\b[\s'\x22:=]+[^\s]+"
    r"|(?:sk-|ghp_|github_pat_|AKIA|xox[baprs]-|AIza|eyJ)[\w.-]{12,}"
    r"|-----BEGIN [A-Z ]*PRIVATE KEY-----|https?://[^\s]*[@?#])")


class AsideError(Exception):
    """Stable code only. Do not forward stderr, JSON parse details or command arguments."""
    def __init__(self, code):
        self.code = code
        super().__init__(code)


def _valid(argv):
    if not isinstance(argv, list) or not all(isinstance(s, str) and "\0" not in s for s in argv):
        return False
    if (len(argv) == 7 and argv[:5] == ["session", "list", "--host", "local", "--limit"]
            and argv[6] == "--json"):
        return argv[5] in {str(n) for n in range(1, 201)}
    return (len(argv) == 7 and argv[:3] == ["memory", "search", "--limit"]
            and argv[3] in {str(n) for n in range(1, 11)}
            and argv[4:6] == ["--json", "--"] and 0 < len(argv[6]) <= 500)


def _unique(pairs):
    data = dict(pairs)
    if len(data) != len(pairs):
        raise AsideError("malformed")
    return data


def _read(child, deadline):
    buf = bytearray()
    with selectors.DefaultSelector() as selector:
        selector.register(child.stdout, selectors.EVENT_READ)
        while True:
            left = deadline - time.monotonic()
            if left <= 0 or not selector.select(left):
                raise AsideError("timeout")
            chunk = os.read(child.stdout.fileno(), 65536)
            if not chunk:
                break
            buf.extend(chunk)
            if len(buf) > _MAX_BYTES:
                raise AsideError("too-large")
    if child.wait(timeout=max(0, deadline - time.monotonic())):
        raise AsideError("failed")
    try:
        return json.loads(buf.decode("utf-8"), object_pairs_hook=_unique)
    except (ValueError, RecursionError):
        raise AsideError("malformed") from None


def run(argv, timeout=8):
    """Execute a fixed argument vector. Never resolve a program from the project or PATH."""
    if not _valid(argv) or type(timeout) not in (float, int) or not 0 < timeout <= 120:
        raise AsideError("invalid")
    if os.name != "posix":
        raise AsideError("unavailable")
    if not _SLOTS.acquire(blocking=False):
        raise AsideError("busy")
    try:
        home = Path.home()
        cli = home / ".local/bin/aside"
        if not home.is_absolute() or not cli.is_file() or not os.access(cli, os.X_OK):
            raise AsideError("unavailable")
        env = {"HOME": str(home), "PATH": "/usr/bin:/bin", "LANG": "en_US.UTF-8",
               "CI": "1", "NO_UPDATE_NOTIFIER": "1", "ASIDE_CLI_UPDATE_CHECK": "0"}
        with subprocess.Popen([str(cli), *argv], cwd=str(home), env=env,
                              stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL) as child:
            try:
                return _read(child, time.monotonic() + timeout)
            finally:
                if child.poll() is None:
                    child.kill()
    except subprocess.TimeoutExpired:
        raise AsideError("timeout") from None
    except (OSError, RuntimeError, ValueError):
        raise AsideError("unavailable") from None
    finally:
        _SLOTS.release()


def _text(value, maximum):
    if not isinstance(value, str):
        return ""
    cleaned = "".join(" " if ch.isspace() else ch for ch in value if ch.isspace() or
                      unicodedata.category(ch) not in ("Cc", "Cf", "Cs"))
    if _SECRET.search(cleaned):
        return ""
    return " ".join(cleaned.split())[:maximum]


def _timestamp(value):
    if not isinstance(value, str) or len(value) > 40:
        return False
    try:
        return datetime.fromisoformat(value.replace("Z", "+00:00")).tzinfo is not None
    except ValueError:
        return False


def _rows(value):
    if not isinstance(value, list) or not all(isinstance(row, dict) for row in value):
        raise AsideError("malformed")
    return value


def sessions(limit=30):
    """List public local sessions only. An absent or ambiguous privacy flag is never public."""
    if type(limit) is not int or not 1 <= limit <= 200:
        raise AsideError("invalid")
    data = run(["session", "list", "--host", "local", "--limit", str(limit), "--json"])
    rows = _rows(data.get("sessions") if isinstance(data, dict) else None)
    counts = Counter(row["id"] for row in rows if isinstance(row.get("id"), str))
    result = []
    for row in rows:
        sid, status = row.get("id"), row.get("status")
        if (row.get("incognito") is not False or not isinstance(sid, str) or not _ID.fullmatch(sid)
                or counts[sid] != 1 or not isinstance(status, str) or not re.fullmatch(r"[a-z][a-z_-]{0,31}", status)
                or not all(_timestamp(row.get(k)) for k in ("createdAt", "updatedAt"))):
            continue
        result.append(dict(id=sid, title=_text(row.get("title"), 160) or "Aside", status=status,
                           createdAt=row["createdAt"], updatedAt=row["updatedAt"]))
        if len(result) == limit:
            break
    return result


def search(query, limit=5):
    """Search Aside memory only. Never surface absolute filenames or raw record metadata."""
    if (type(limit) is not int or not 1 <= limit <= 10 or not isinstance(query, str)
            or len(query) > 500 or "\0" in query or not _text(query, 500)):
        raise AsideError("invalid")
    rows = _rows(run(["memory", "search", "--limit", str(limit), "--json", "--", query.strip()]))
    result = []
    for row in rows:
        if row.get("incognito", False) is not False:
            continue
        text = _text(row.get("excerpt"), 600)
        if not text:
            continue
        path = row.get("path")
        name = _text(re.split(r"[\\/]", path)[-1], 120) if isinstance(path, str) else ""
        source = name if name.lower().endswith(".md") else "Aside"
        if type(row.get("line")) is int and 0 < row["line"] < 10**8:
            source += ":" + str(row["line"])
        result.append(dict(title=_text(row.get("title"), 160) or source, text=text, source=source))
        if len(result) == limit:
            break
    return result
