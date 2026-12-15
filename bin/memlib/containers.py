"""On-demand local OrbStack measurements. No worker or persistent cache."""
import os
from pathlib import Path
import re
import subprocess
import sys
import threading
import time


_DOCKER = ("/usr/local/bin/docker", "/opt/homebrew/bin/docker")
_FORMAT = "{{.Name}}\t{{.CPUPerc}}\t{{.MemUsage}}"
_POWER = {"": 0, "k": 1, "m": 2, "g": 3, "t": 4, "p": 5, "e": 6}
_LOCK = threading.Lock()
_cache = None


def _parse(output):
    rows = []
    for line in output.splitlines():
        parts = line.split("\t")
        if len(parts) != 3:
            continue
        name, cpu, usage = (part.strip() for part in parts)
        # Only the first quantity is usage. The second is the container limit.
        memory = re.fullmatch(r"([0-9]{1,20}(?:\.[0-9]+)?)\s*([kmgtpe]?)(i?)b",
                              usage.partition("/")[0].strip(), re.I)
        if not (memory and re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_.-]*", name)
                and re.fullmatch(r"[0-9]{1,10}(?:\.[0-9]+)?%", cpu)):
            continue
        quantity, prefix, binary = memory.groups()
        scale = (1024 if binary else 1000) ** _POWER[prefix.lower()]
        rows.append(dict(name=name, cpu=float(cpu[:-1]), rss=int(float(quantity) * scale)))
    if not rows and output.strip():
        raise OSError("Unreadable container statistics")
    return sorted(rows, key=lambda row: (-row["cpu"], -row["rss"], row["name"]))


def _read():
    if sys.platform != "darwin":
        raise OSError("Unsupported platform")
    socket = Path.home() / ".orbstack" / "run" / "docker.sock"
    cli = next((exe for exe in _DOCKER if os.path.isfile(exe) and os.access(exe, os.X_OK)), None)
    if not cli or not socket.is_socket():
        raise OSError("OrbStack unavailable")
    # Resolve the socket above. Docker itself gets no user config or remote context.
    result = subprocess.run([cli, "--host", "unix://" + str(socket), "stats",
                             "--no-stream", "--format", _FORMAT],
                            env={"LC_ALL": "C", "PATH": "/usr/bin:/bin", "HOME": "/var/empty"},
                            capture_output=True, encoding="utf-8", errors="replace", timeout=6)
    if result.returncode:
        raise OSError("OrbStack unavailable")
    return _parse(result.stdout)


def snapshot():
    """Return a fresh copy. Concurrent requests share successes and failures for 30 s."""
    global _cache
    with _LOCK:
        if _cache is None or time.monotonic() >= _cache[0]:
            try:
                rows = _read()
            except (OSError, subprocess.SubprocessError):
                rows = None
            _cache = time.monotonic() + 30, rows
        if _cache[1] is None:
            raise OSError("OrbStack unavailable")
        return [dict(row) for row in _cache[1]]
