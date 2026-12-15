"""Small POSIX process sampler. No environment, command line or executable
path is returned. All names, including those for unknown programs, are fixed
labels. CPU percentages count 100 per core. macOS uses the ps estimate.
Linux uses CPU time since the previous sample for monitored processes, with
the ps lifetime mean for new processes or inaccessible procfs counters.
RSS is in bytes and can include pages shared with other processes.
"""
import calendar
import math
import os
import re
import subprocess
import sys
import time


_CLI = {"claude": "claude", "claude-code": "claude", "codex": "codex",
        "agy": "agy", "gemini": "gemini", "grok": "grok",
        "hermes": "hermes", "openclaw": "openclaw"}
_HOSTS = {
    "Claude": "claude", "Codex": "codex", "Antigravity": "agy",
    "Orca": "orca", "Orca Agents": "orca", "orca-terminal-host": "orca",
    "orca-remote": "orca", "orca-sidecar": "orca", "orca-menu-bar": "orca",
    "OrbStack": "orbstack", "OrbStack Helper": "orbstack",
    "llama-server": "model", "ollama": "model", "Ollama": "model", "LM Studio": "model",
    "openclaw-gateway": "openclaw", "hermes-gateway": "hermes",
    "codex app-server": "codex",
}
_TOOLS = {"node_repl", "codex-code-mode-host", "codedb", "MCP"}
_KNOWN = _TOOLS | {"node", "nodejs", "bun", "npm", "npx", "python", "uv", "uvx",
                   "ruby", "java", "git", "rg", "cargo", "go", "ssh", "sh",
                   "zsh", "fish", "bash", "login", "deno", "make", "docker"}
_WRAPPERS = {"node", "nodejs", "bun", "python"}
_INSPECT = _WRAPPERS | {"codex", "openclaw", "hermes"}
_SCRIPTS = {"@openai/codex": "codex", "@anthropic-ai/claude-code": "claude",
            "@google/gemini-cli": "gemini", "openclaw": "openclaw",
            "hermes-agent": "hermes", "grok": "grok", "agy": "agy"}
_MONTH = {m: i for i, m in enumerate("Jan Feb Mar Apr May Jun Jul Aug Sep Oct Nov Dec".split(), 1)}


def supported():
    return sys.platform in ("darwin", "linux")


def _identity(comm):
    """Match executable names or known installation layouts, never arbitrary arguments."""
    name = os.path.basename(comm)
    if comm.startswith("npm exec "):
        return ("MCP" if _mcp(comm[9:]) else "npm"), ""
    if name in _HOSTS:
        return name, _HOSTS[name]
    if name in _CLI:
        return name, _CLI[name]
    if "/.orca-remote/" in comm and name == "node":
        return "orca-remote", "orca"
    if re.search(r"/(?:\.claude|\.local/share/claude)/versions/\d+(?:\.\d+)+$", comm):
        return "claude", "claude"
    if re.fullmatch(r"python[.0-9]*", name, re.I):
        if "/.hermes/" in comm:
            return "hermes-gateway", "hermes"
        return "python", ""
    if name in _KNOWN:
        return name, ""
    if _mcp(name):
        return "MCP", ""
    return "other", ""


def _mcp(text):
    return ("@wonderwhy-er/desktop-commander" in text or
            bool(re.search(r"(?:^|[ /@._-])(?:mcp|modelcontextprotocol)(?:$|[ /._-])", text.lower())))


def _launcher(name, args):
    """Inspect only a runtime's entry point. A prompt that mentions an agent is irrelevant."""
    tokens = args[:1024].split(None, 4)
    if len(tokens) < 2:
        return None
    script = tokens[1]
    mode = tokens[2] if len(tokens) > 2 else ""
    if name == "codex":
        return ("codex app-server", "codex") if script in {"app-server", "daemon"} else None
    if name in ("openclaw", "hermes"):
        return (name + "-gateway", name) if script == "gateway" else None
    if script == "-m" and len(tokens) >= 3:
        script = tokens[2]
        mode = tokens[3] if len(tokens) > 3 else ""
    if script.startswith("-"):
        return None
    if _mcp(script):
        return "MCP", ""
    base = os.path.basename(script)
    for package, agent in _SCRIPTS.items():
        if ("/node_modules/" + package + "/" in script or
                base in {agent, agent + ".js", agent + ".mjs"} or
                (agent == "hermes" and base == "hermes_cli")):
            if agent == "codex" and mode in {"app-server", "daemon"}:
                return "codex app-server", agent
            if agent in ("openclaw", "hermes") and mode == "gateway":
                return agent + "-gateway", agent
            return name, agent
    return None


def _start(fields):
    # Both ps implementations receive TZ=UTC and LC_ALL=C. The process locale
    # and DST transitions must not alter a PID's birth time across samples.
    hour, minute, second = map(int, fields[3].split(":"))
    return calendar.timegm((int(fields[4]), _MONTH[fields[1]], int(fields[2]), hour, minute, second))


def _ps(selector, columns, timeout=5):
    result = subprocess.run(["ps", *selector, "-ww", "-o", columns],
                            env={"LC_ALL": "C", "TZ": "UTC", "PATH": os.defpath},
                            capture_output=True, encoding="utf-8", errors="replace", timeout=timeout)
    if result.returncode and not result.stdout:
        raise OSError("ps unavailable")
    return result.stdout.split("\n")


def _rows(lines):
    for line in lines:
        parts = line.split(None, 9)
        if len(parts) != 10:
            continue
        try:
            pid, ppid = int(parts[0]), int(parts[1])
            start, cpu, rss = _start(parts[2:7]), float(parts[7]), int(parts[8]) * 1024
        except (KeyError, ValueError, OverflowError):
            continue
        if pid < 1 or ppid < 0 or rss < 0 or cpu < 0 or not math.isfinite(cpu):
            continue
        if ppid == os.getpid() and os.path.basename(parts[9]) == "ps":
            continue
        name, agent = _identity(parts[9])
        yield dict(pid=pid, ppid=ppid, start=start, name=name, agent=agent, cpu=cpu, rss=rss)


_linux_previous = {}


def _linux_cpu(rows):
    """Keep a single baseline per observed birth, never charge child ticks twice."""
    global _linux_previous
    now = time.monotonic()
    hz = os.sysconf("SC_CLK_TCK")
    current = {}
    for group in groups(rows):
        for row in group["processes"]:
            try:
                with open("/proc/%d/stat" % row["pid"], "rb") as f:
                    # comm may itself include spaces and parentheses. After the
                    # final ')' the first field is state (3). Read 14, 15, 22.
                    fields = f.read(4096).rsplit(b") ", 1)[1].split()
                ticks = int(fields[11]) + int(fields[12])
                identity = (row["pid"], int(fields[19]))
            except (OSError, ValueError, IndexError):
                continue
            current[identity] = (now, ticks)
            before, last = _linux_previous.get(identity, (now, ticks))
            if now > before and ticks >= last and hz > 0:
                row["cpu"] = round((ticks - last) * 100 / (hz * (now - before)), 2)
    _linux_previous = current


def snapshot(timeout=5):
    """Read this user's process tree. Only ask for command lines for ambiguous
    launchers, and verify PID, UID and birth time again before classifying."""
    if not supported():
        return []
    uid = str(os.getuid())
    rows = list(_rows(_ps(["-U", uid], "pid=,ppid=,lstart=,%cpu=,rss=,comm=", timeout=timeout)))
    targets = {str(r["pid"]): r for r in rows if r["name"] in _INSPECT}
    if targets:
        try:
            lines = _ps(["-p", ",".join(targets)], "pid=,ruid=,lstart=,args=", timeout=timeout)
        except (OSError, subprocess.TimeoutExpired):
            lines = []  # A short-lived launcher can disappear between calls.
        for line in lines:
            parts = line.split(None, 7)
            if len(parts) != 8 or parts[0] not in targets or parts[1] != uid:
                continue
            row = targets[parts[0]]
            try:
                if row["start"] != _start(parts[2:7]):
                    continue
            except (KeyError, ValueError, OverflowError):
                continue
            identity = _launcher(row["name"], parts[-1])
            if identity:
                row["name"], row["agent"] = identity
    if sys.platform == "linux":
        _linux_cpu(rows)
    return rows


def groups(rows):
    """Partition by nearest agent root. Merge wrappers with their executable
    and host helpers with their host. Standalone tools have uncertain owners.
    Ignore unrelated trees and edges referencing a reused parent PID."""
    by_pid = {row["pid"]: row for row in rows}
    owners = {}
    grouped = {}
    for pid in by_pid:
        path = []
        current = pid
        while current in by_pid and current not in owners and current not in path:
            path.append(current)
            child = by_pid[current]
            current = child["ppid"]
            if current in by_pid and by_pid[current]["start"] > child["start"]:
                current = None
                break
        owner = owners.get(current)
        for key in reversed(path):
            row = by_pid[key]
            agent = row["agent"]
            if agent:
                kind = "shared" if row["name"] in _HOSTS else "agent"
                if not (owner and owner["agent"] == agent and owner["kind"] == kind
                        and (kind == "shared" or (owner["pid"] == row["ppid"]
                                                  and by_pid[row["ppid"]]["name"] in _WRAPPERS))):
                    owner = None
            elif not owner and row["name"] in _TOOLS:
                kind = "unassigned"
            else:
                owners[key] = owner
                continue
            if not owner:
                owner = grouped[key] = dict(pid=key, start=row["start"], agent=agent,
                                            kind=kind, cpu=0.0, rss=0, processes=[])
            owners[key] = owner

    for row in by_pid.values():
        owner = owners[row["pid"]]
        if owner:
            owner["cpu"] += row["cpu"]
            owner["rss"] += row["rss"]
            owner["processes"].append(row)
    for group in grouped.values():
        group["cpu"] = round(group["cpu"], 2)
        group["processes"].sort(key=lambda r: (r["pid"] != group["pid"], r["pid"]))
    return sorted(grouped.values(), key=lambda g: (-g["rss"], g["pid"]))
