"""Optional local sampler. No transcript contents, environment or command lines in storage."""
from collections import deque
from contextlib import closing, contextmanager
import json
import os
from pathlib import Path
import re
import signal
import sqlite3
import subprocess
import sys
import tempfile
import threading
import time

from . import processes, monitor_system

INTERVAL = 15
RETENTION = 24 * 3600
IDLE = 5 * 60
QUIET = 30 * 60
GIB = 1024 ** 3
TOOL_LIMIT = 200
TOOLS = {"node", "nodejs", "MCP", "node_repl", "codedb"}
SID = re.compile(r"[A-Za-z0-9][A-Za-z0-9_.-]{3,127}")
UUID = r"[0-9a-fA-F]{8}-(?:[0-9a-fA-F]{4}-){3}[0-9a-fA-F]{12}"
ROLLOUT = re.compile(r"/sessions/(?:\d+/)*rollout-[^/]*?(" + UUID + r")\.jsonl$")
CLAUDE = re.compile(r"/projects/[^/]+/(" + UUID + r")\.jsonl$")


def project_name(path):
    if not path:
        return ""
    path = os.path.normpath(path)
    if path == os.path.expanduser("~"):
        return "~"
    name = os.path.basename(path)
    if re.search(r"(?:sk-|gh[pousr]_|AKIA|token[=:_]|password[=:_])", name, re.I):
        return ""
    return "".join(ch for ch in name if ch.isprintable())[:80]


def key(row):
    return "%d-%d" % (row["pid"], row["start"])


_WRITER = re.compile(r"/thread-writer-locks/(" + UUID + r")\.lock$")
_PRESENCE = re.compile(r"/\.gemini/antigravity(?:-cli)?/presence/(" + UUID + r")\.lock$")


def _claude_link(proc):
    """Claude's PID registry also stores ps lstart in UTC. Never trust the PID alone."""
    path = Path.home() / ".claude" / "sessions" / ("%d.json" % proc["pid"])
    try:
        if path.is_symlink() or not path.is_file() or path.stat().st_size > 65536:
            return None
        data = _read(path)
    except OSError:
        return None
    if (not isinstance(data, dict) or data.get("pid") != proc["pid"] or
            data.get("procStart") != time.asctime(time.gmtime(proc["start"])) or
            not isinstance(data.get("sessionId"), str) or not re.fullmatch(UUID, data["sessionId"])):
        return None
    cwd = data.get("cwd")
    return data["sessionId"], project_name(cwd) if isinstance(cwd, str) and os.path.isabs(cwd) else ""


def _codex_home(root):
    home = Path.home()
    accounts = home / "Library" / "Application Support" / "orca" / "codex-accounts"
    return root == home / ".codex" or (root.name == "home" and root.parent.parent == accounts
                                      and root.parent.name != "..")


def _codex_primary(ids, roots):
    """Resolve multiple open writers only if all other threads are known subagents."""
    if len(roots) != 1 or len(ids) > 128:
        return ""
    root = next(iter(roots))
    if not _codex_home(root):
        return ""
    query = "SELECT id, thread_source FROM threads WHERE id IN (%s)" % ",".join("?" * len(ids))
    try:
        states = [p for p in root.glob("state_*.sqlite") if re.fullmatch(r"state_\d+", p.stem)]
        database = max(states, key=lambda p: int(p.stem.split("_")[1]))
        if database.is_symlink() or not database.is_file():
            return ""
        with closing(sqlite3.connect(database.as_uri() + "?mode=ro", uri=True, timeout=.2)) as db:
            sources = dict(db.execute(query, tuple(ids)))
    except (OSError, ValueError, sqlite3.Error):
        return ""
    main = [sid for sid in ids if sources.get(sid) != "subagent"]
    return main[0] if len(main) == 1 and sources.get(main[0]) == "user" else ""


def file_links(groups):
    """Join process metadata only. Project paths and timestamps never establish identity."""
    agents = {p["pid"]: (p, g) for g in groups if g["kind"] == "agent" for p in g["processes"]
              if p["agent"] and p["agent"] == g["agent"]}
    result = {key(g): {"project": "", "sid": "", "source": "process"} for g in groups}
    if not agents:
        return result
    try:
        stream = subprocess.run(["lsof", "-nP", "-a", "-p", ",".join(map(str, agents)), "-Fpfn"],
                                capture_output=True, timeout=3, encoding="utf-8", errors="replace").stdout
    except (OSError, subprocess.TimeoutExpired):
        stream = ""
    group = None
    ids, roots = {}, {}
    fd = ""
    for line in stream.splitlines():
        if line.startswith("p") and line[1:].isdigit():
            _, group = agents.get(int(line[1:]), (None, None))
            fd = ""
        elif line.startswith("f"):
            fd = line[1:]
        elif group and line.startswith("n/"):
            k = key(group)
            path = line[1:]
            if fd == "cwd":
                result[k]["project"] = project_name(path)
                continue
            agent = group["agent"]
            match = None
            if agent == "codex":
                match = _WRITER.search(path)
                if match and not _codex_home(Path(path[:match.start()])):
                    continue
                match = match or ROLLOUT.search(path)
                if match:
                    roots.setdefault(k, set()).add(Path(path[:match.start()]))
            elif agent == "agy":
                match = _PRESENCE.search(path)
                if match and Path(path[:match.start()]) != Path.home():
                    continue
            elif agent == "claude":
                match = CLAUDE.search(path)
            if match:
                ids.setdefault(k, set()).add(match[1])
    for proc, group in agents.values():
        if group["agent"] == "claude":
            entry = _claude_link(proc)
            if entry:
                sid, project = entry
                k = key(group)
                ids.setdefault(k, set()).add(sid)
                result[k]["project"] = project or result[k]["project"]
    for g in groups:
        k = key(g)
        candidates = ids.get(k, set())
        if len(candidates) == 1:
            result[k].update(sid=next(iter(candidates)), source="file")
        elif len(candidates) > 1 and g["agent"] == "codex":
            sid = _codex_primary(candidates, roots[k])
            if sid:
                result[k].update(sid=sid, source="file")
        if not result[k]["project"] and sys.platform.startswith("linux"):
            try:
                result[k]["project"] = project_name(os.readlink("/proc/%d/cwd" % g["pid"]))
            except OSError:
                pass
    return result


def _write(path, data):
    fd, tmp = tempfile.mkstemp(dir=str(path.parent))
    try:
        with os.fdopen(fd, "w", encoding="utf8") as out:
            json.dump(data, out, ensure_ascii=False, separators=(",", ":"))
        os.replace(tmp, path)
    finally:
        Path(tmp).unlink(missing_ok=True)


def _read(path):
    try:
        return json.loads(path.read_text(encoding="utf8"))
    except (OSError, ValueError):
        return {}


class Store:
    def __init__(self, hub):
        self.root = Path(hub).resolve() / ".cache" / "monitor"
        self.enabled = self.root / "enabled"
        self.live = self.root / "live.json"
        self.db = self.root / "history.sqlite3"
        self.lock = self.root / "collector.lock"

    def prepare(self):
        self.root.mkdir(parents=True, exist_ok=True, mode=0o700)
        if self.root.is_symlink() or self.root.stat().st_uid != os.getuid():
            raise OSError("Unsafe monitor directory")
        self.root.chmod(0o700)

    @contextmanager
    def acquire(self):
        """Lifetime lock. Kernel releases this even if the sampler crashes."""
        import fcntl
        with self.lock.open("a") as fh:
            try:
                fcntl.flock(fh, fcntl.LOCK_EX | fcntl.LOCK_NB)
            except BlockingIOError:
                yield False
                return
            yield True

    def busy(self):
        if not self.lock.exists() or not processes.supported():
            return False
        with self.acquire() as acquired:
            return not acquired

    def request_sample(self):
        if self.enabled.is_file():
            (self.root / "refresh").touch(mode=0o600)

    def record_hook(self, agent, sid, cwd):
        if not self.enabled.is_file() or not processes.supported() or not SID.fullmatch(sid):
            return
        rows = processes.snapshot(timeout=.5)
        parents = {r["pid"]: r["ppid"] for r in rows}
        owner = {p["pid"]: g for g in processes.groups(rows) if g["kind"] == "agent"
                 for p in g["processes"]}
        pid = os.getppid()
        for _ in range(40):
            g = owner.get(pid)
            if g:
                if g["agent"] == agent and g["start"] > 0:
                    _write(self.root / ("hook-" + key(g)), dict(sid=sid, project=project_name(cwd),
                           agent=agent, ts=int(time.time()), source="hook"))
                break
            if pid not in parents or pid <= 1:
                break
            pid = parents[pid]

    def save(self, live, alerts, keep):
        _write(self.live, live)
        if not keep and not alerts:
            return
        ts = live["ts"]
        rows = live["groups"]
        summary = {k: live["system"].get(k) for k in ("pressure", "cpu", "ram_used", "swap_used", "tools")}
        largest = next((g for g in rows if g["kind"] == "agent"), None)
        if largest:
            summary["largest"] = {k: largest[k] for k in ("pid", "agent", "project", "rss")}
        summary.update(ts=ts, rss=sum(r["rss"] for r in rows), count=sum(r["kind"] == "agent" for r in rows))
        detail = [{k: g[k] for k in ("pid", "start", "kind", "project", "agent", "sid", "state", "rss", "cpu")}
                  for g in rows]
        with closing(sqlite3.connect(self.db, timeout=2)) as db, db:
            db.execute("BEGIN")
            db.execute("CREATE TABLE IF NOT EXISTS samples(ts INTEGER PRIMARY KEY, summary TEXT, detail TEXT)")
            db.execute("CREATE TABLE IF NOT EXISTS alerts(ts INTEGER, record TEXT)")
            db.execute("INSERT OR REPLACE INTO samples VALUES(?,?,?)",
                       (ts, json.dumps(summary), json.dumps(detail, separators=(",", ":"))))
            db.executemany("INSERT INTO alerts VALUES(?,?)", [(ts, json.dumps(a)) for a in alerts])
            for table in ("samples", "alerts"):
                db.execute("DELETE FROM " + table + " WHERE ts < ?", (ts - RETENTION,))

    def read(self, details=False, limit=-1, alert_limit=100):
        now = int(time.time())
        live = _read(self.live)
        enabled = self.enabled.exists()
        running = enabled and self.busy() and 0 <= now - live.get("ts", 0) <= 3 * INTERVAL
        data = dict(supported=processes.supported(), enabled=enabled, running=running,
                    ts=live.get("ts", 0), interval=INTERVAL, system={}, groups=[], history=[], alerts=[])
        if running:
            data.update(system=live.get("system", {}), groups=live.get("groups", []))
        if self.db.exists():
            with closing(sqlite3.connect(self.db.as_uri() + "?mode=ro", uri=True, timeout=1)) as db:
                fields = "summary, detail" if details else "summary"
                if not db.execute("SELECT 1 FROM sqlite_master WHERE name='samples'").fetchone():
                    return data
                for row in db.execute("SELECT " + fields + " FROM samples WHERE ts>=? ORDER BY ts DESC LIMIT ?",
                                      (now - RETENTION, limit)):
                    point = json.loads(row[0])
                    if details:
                        point["groups"] = json.loads(row[1])
                    data["history"].append(point)
                data["history"].reverse()
                data["alert_count"] = db.execute("SELECT count(*) FROM alerts WHERE ts>=?", (now - RETENTION,)).fetchone()[0]
                data["alerts"] = [json.loads(r[0]) for r in db.execute(
                    "SELECT record FROM alerts WHERE ts>=? ORDER BY ts DESC, rowid DESC LIMIT ?",
                    (now - RETENTION, alert_limit))]
        return data


class Tracker:
    """Per-process generations. Quiet CPU by itself is never proof that work is saved."""
    def __init__(self, store):
        self.store = store
        self.tracks = {}
        self.links = {}
        self.since_warn = None
        self.since_many = None
        self.cooldowns = {}
        self.next_lookup = 0
        self.last_sample = 0

    def update(self, rows, system, now):
        groups = processes.groups(rows)
        system = dict(system, tools=sum(p["name"] in TOOLS for g in groups for p in g["processes"]))
        if not self.last_sample or not 0 <= now - self.last_sample <= 3 * INTERVAL:
            self.tracks.clear()
            self.links.clear()
            self.since_warn = None
            self.since_many = None
        self.last_sample = now
        self.cooldowns = {k: t for k, t in self.cooldowns.items() if t > now}
        live_keys = {key(g) for g in groups}
        self.tracks = {k: v for k, v in self.tracks.items() if k in live_keys}
        self.links = {k: v for k, v in self.links.items() if k in live_keys}
        for path in self.store.root.glob("hook-*"):
            k = path.name[5:]
            info = _read(path)
            if k in live_keys and info.get("source") == "hook":
                self.links[k] = info
            elif now - info.get("ts", 0) > 90:
                path.unlink(missing_ok=True)
        need_files = [g for g in groups if g["kind"] == "agent" and
                      (key(g) not in self.links or
                       (now >= self.next_lookup and self.links[key(g)]["source"] != "hook"))]
        if need_files:
            for k, info in file_links(need_files).items():
                # A CLI can switch conversations without changing its PID.
                if self.links.get(k, {}).get("sid") != info.get("sid"):
                    self.tracks.pop(k, None)
                self.links[k] = info
        if now >= self.next_lookup:
            self.next_lookup = now + 60

        alerts = []

        def alert(code, group=None):
            g = group or {}
            identity = (code, key(g) if g else "")
            if identity not in self.cooldowns:
                self.cooldowns[identity] = now + 1800
                alerts.append(dict(ts=now, code=code, pid=g.get("pid", 0), agent=g.get("agent", ""),
                                   project=g.get("project", ""), rss=g.get("rss", 0),
                                   swap_used=system["swap_used"], tools=system["tools"]))

        by_pid = {p["pid"]: p for p in rows}
        for g in groups:
            k = key(g)
            if g["kind"] == "agent":
                ancestor = by_pid[g["pid"]]
                for _ in range(40):
                    parent = by_pid.get(ancestor["ppid"])
                    if not parent or parent["start"] > ancestor["start"]:
                        break
                    if parent["agent"] == "orca":
                        g["host"] = "Orca"
                        break
                    ancestor = parent
            link = self.links.get(k, {})
            if link.get("agent", g["agent"]) != g["agent"]:
                link = {}
            g.update(project=link.get("project", ""), sid=link.get("sid", ""),
                     source=link.get("source", "process"))
            members = {key(p) for p in g["processes"]}
            track = self.tracks.setdefault(k, dict(first=now, last=0, members=members, memory=deque()))
            active = g["cpu"] >= 1 or members != track["members"]
            track["members"] = members
            track["last"] = max(track["last"], link.get("ts", 0), now if active else 0)
            g["last"] = track["last"]
            quiet = max(track["first"], track["last"])
            g["quiet_since"] = quiet
            idle = now - quiet
            g["state"] = ("idle" if idle >= IDLE else "active" if g["last"] >= now - IDLE else "unknown")
            root = next(p for p in g["processes"] if p["pid"] == g["pid"])
            if g["kind"] == "unassigned" and root["ppid"] == 1 and idle >= QUIET:
                if not track.get("suspect"):
                    alert("orphan", g)
                track["suspect"] = True
                g["state"] = "suspect"
            else:
                track["suspect"] = False
            memory = track["memory"]
            memory.append((now, g["rss"]))
            while memory[0][0] < now - 300:
                memory.popleft()
            if g["kind"] == "agent" and g["rss"] - min(r for _, r in memory) >= GIB:
                alert("growth", g)
        # An accumulation of small tools can escape every individual RSS threshold.
        if system["tools"] < TOOL_LIMIT:
            self.since_many = None
        elif self.since_many is None:
            self.since_many = now
        elif now - self.since_many >= IDLE:
            alert("accumulation")
        level = system["pressure"]
        if level == "critical":
            alert("critical")
        if level == "warn":
            if self.since_warn is None:
                self.since_warn = now
            elif now - self.since_warn >= 120:
                alert("pressure")
        else:
            self.since_warn = None
        groups.sort(key=lambda g: (-g["rss"], g["pid"]))
        return dict(ts=now, system=system, groups=groups), alerts


def notify(alerts, language):
    """No project or identity in desktop notifications. The hub always has the detail."""
    if sys.platform != "darwin" or not alerts:
        return
    codes = {a["code"] for a in alerts}
    fr = language == "fr"
    if "critical" in codes:
        msg = "Pression mémoire critique" if fr else "Critical memory pressure"
    elif "pressure" in codes:
        msg = "Pression mémoire élevée depuis 2 minutes" if fr else "High memory pressure for 2 minutes"
    elif "accumulation" in codes:
        msg = "Nombre élevé de processus auxiliaires" if fr else "High number of helper processes"
    elif "growth" in codes:
        msg = "Hausse rapide de la mémoire d’un groupe" if fr else "Rapid memory growth in a process group"
    else:
        msg = "Outil isolé à vérifier" if fr else "Review an unattached tool"
    try:
        subprocess.run(["/usr/bin/osascript", "-e", 'display notification "' + msg + '" with title "mem monitor"'],
                       timeout=3, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    except (OSError, subprocess.TimeoutExpired):
        pass


def worker(store, language):
    os.umask(0o077)
    stop = threading.Event()
    signal.signal(signal.SIGTERM, lambda *_: stop.set())
    signal.signal(signal.SIGINT, lambda *_: stop.set())
    with store.acquire() as acquired:
        if not acquired or not store.enabled.exists():
            return
        store.live.unlink(missing_ok=True)
        tracker = Tracker(store)
        next_sample = next_save = 0
        while store.enabled.exists() and not stop.is_set():
            now = int(time.time())
            refresh = store.root / "refresh"
            if time.monotonic() >= next_sample or refresh.exists():
                refresh.unlink(missing_ok=True)
                next_sample = time.monotonic() + INTERVAL
                try:
                    rows = processes.snapshot()
                    if not rows:
                        raise OSError("Empty process snapshot")
                    live, alerts = tracker.update(rows, monitor_system.sample(), now)
                    keep = now >= next_save or now < next_save - 60
                    store.save(live, alerts, keep)
                    if keep:
                        next_save = now + 60
                    if _read(store.enabled).get("notify", True):
                        notify(alerts, language)
                    (store.root / "error").unlink(missing_ok=True)
                except (OSError, ValueError, sqlite3.Error, subprocess.SubprocessError) as exc:
                    _write(store.root / "error", dict(ts=now, error=type(exc).__name__))
            stop.wait(min(1, max(0, next_sample - time.monotonic())))


def launch(store, script, language, wait=False):
    """One optional background worker per hub, independent of the UI process."""
    if not processes.supported() or not store.enabled.exists():
        return False
    if not store.busy():
        env = {k: os.environ[k] for k in ("HOME", "PATH", "LANG", "LC_ALL", "TMPDIR", "TZ") if k in os.environ}
        env.update(MEM_HUB=str(store.root.parent.parent), MEM_LANG=language)
        subprocess.Popen([sys.executable, script, "monitor", "--worker"], env=env,
                         start_new_session=True, cwd=os.path.expanduser("~"), stdin=subprocess.DEVNULL,
                         stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    if wait:
        for _ in range(70):
            if store.busy() and 0 <= time.time() - _read(store.live).get("ts", 0) < 3 * INTERVAL:
                return True
            time.sleep(.1)
        return False
    return True


def enable(store, script, language, notifications=True):
    if not processes.supported():
        return False
    store.prepare()
    _write(store.enabled, {"notify": notifications})
    return launch(store, script, language, wait=True)


def disable(store, purge=False, restarting=False):
    # Cooperative stop, never signal a PID read from a cache.
    store.enabled.unlink(missing_ok=True)
    for _ in range(100):
        if not store.busy():
            store.live.unlink(missing_ok=True)
            if purge:
                store.db.unlink(missing_ok=True)
                (store.root / "error").unlink(missing_ok=True)
            if purge or not restarting:
                for path in store.root.glob("hook-*"):
                    path.unlink(missing_ok=True)
            return True
        time.sleep(.1)
    return False
