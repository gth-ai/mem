"""Join current, local processes to the hub without putting titles or paths in telemetry."""
import hashlib
import os
from pathlib import Path
import re
import shutil
import sys
import time

from . import monitor


def thread_key(row):
    return hashlib.sha256((row["root"] + "\0" + row["name"]).encode()).hexdigest()[:20]


def identity(g):
    return g["agent"], g["sid"]


def session_id(s):
    return s["agent"], s["id"]


def app_name(g):
    if g["kind"] != "shared" or sys.platform != "darwin":
        return ""
    name = {"orca": "Orca", "orbstack": "OrbStack", "claude": "Claude", "codex": "Codex",
            "agy": "Antigravity"}.get(g["agent"])
    if g["agent"] == "model":
        name = {"LM Studio": "LM Studio", "Ollama": "Ollama", "ollama": "Ollama"}.get(g["processes"][0]["name"])
    return name if name and Path("/Applications", name + ".app").is_dir() else ""


def project_store(cwd, stores):
    if not cwd or not os.path.isabs(cwd):
        return ""
    root = Path(cwd).resolve()
    # A matching basename is not enough. Never link arbitrary ~/... to global memory.
    eligible = [(len(base.parts), s["label"]) for s in stores if s["kind"] == "projet" and s.get("real")
                for base in [Path(s["real"]).resolve()]
                if root == base or (base != Path.home() and base in root.parents)]
    return max(eligible)[1] if eligible else ""


def plan(session, codex_homes):
    """Derive fixed interactive resume commands from the local index only."""
    if sys.platform != "darwin" or not session:
        return None
    agent, sid = session_id(session)
    flags = {"claude": "--resume", "codex": "resume", "agy": "--conversation", "grok": "--resume"}
    if agent not in flags or not re.fullmatch(monitor.UUID, sid):
        return None
    if agent == "agy" and session.get("app") != "antigravity-cli":
        return None
    cwd = session.get("cwd", "")
    if not os.path.isabs(cwd) or not os.path.isdir(cwd) or not cwd.isprintable():
        return None
    # Do not execute a program from the working directory or the browser request.
    search = [str(Path.home() / ".local/bin"), "/opt/homebrew/bin", "/usr/local/bin"]
    binary = shutil.which(agent, path=os.pathsep.join(search))
    if not binary:
        return None
    prefix = []
    if agent == "codex":
        path = Path(session["path"]).resolve()
        roots = [Path(root).resolve() for root in codex_homes if Path(root).resolve() in path.parents]
        if len(roots) != 1 or roots[0].name != "sessions":
            return None
        prefix = ["/usr/bin/env", "CODEX_HOME=" + str(roots[0].parent)]
    return (os.path.realpath(cwd), tuple(prefix + [binary, flags[agent], sid]))


def stop_reason(g, L):
    if sys.platform != "darwin":
        return L("La commande d’arrêt nécessite macOS.", "Stopping sessions requires macOS.")
    if not g["sid"] or g["source"] not in ("hook", "file"):
        return L("La conversation reste à identifier. Arrêt indisponible.",
                 "The conversation is not yet identified. Stopping is unavailable.")
    if g["pid"] <= 1 or not g["start"] or g["processes"][0]["name"] != g["agent"]:
        return L("Un lanceur gère cette session. Utilise son terminal.",
                 "A launcher manages this session. Use its terminal.")
    # Idle agent tool servers are expected. A shell, build or unknown subprocess might
    # own separate work. Do not end its parent while it is still attached.
    safe = {"MCP", "codedb", "node_repl", "codex-code-mode-host", "uv", "uvx", "npm", "npx"}
    parents = {p["pid"]: p for p in g["processes"]}
    for child in g["processes"][1:]:
        if child["name"] in safe:
            continue
        parent = parents.get(child["ppid"], {})
        if child["name"] in ("node", "python", "bun") and parent.get("name") in safe:
            continue
        return L("L’agent a lancé un autre programme. Vérifie dans son terminal si tu peux le fermer.",
                 "The agent started another program. Check its terminal before closing it.")
    return ""


class Hub:
    def __init__(self, hub, sessions, row, stores, work, codex_homes, L):
        self.store = monitor.Store(hub)
        self.sessions, self.row, self.stores, self.work = sessions, row, stores, work
        self.codex_homes, self.L = codex_homes, L
        self.next_scan = 0
        self.index = {}
        self.recent = {}
        self.launched = {}

    def scan(self, refresh=False):
        if refresh or time.monotonic() >= self.next_scan:
            sessions = {}
            for s in self.sessions():
                # Never resolve two different local files to one target.
                k = session_id(s)
                sessions[k] = s if k not in sessions else None
            self.launched = {k: until for k, until in self.launched.items() if until > time.monotonic()}
            self.index = sessions
            self.next_scan = time.monotonic() + 12
        return self.index

    def resumable(self, s, groups):
        k = session_id(s)
        return bool(self.scan().get(k) and not any(g["kind"] == "agent" and g["agent"] == k[0]
                                                   and g["sid"] in ("", k[1]) for g in groups) and
                    time.monotonic() >= self.launched.get(k, 0) and plan(s, self.codex_homes()))

    def read(self, brief=False):
        data = self.store.read(limit=0 if brief else -1, alert_limit=0 if brief else 100)
        data["recent"] = []
        if not data["groups"] and not self.recent:
            return data
        sessions = self.scan()
        stores = self.stores()
        links = {session_id(ref): dict(root=r["root"], name=r["name"], key=thread_key(r))
                 for r in self.work() for ref in r["sessions"]}
        homes = self.codex_homes()
        for g in data["groups"]:
            k = identity(g)
            s = sessions.get(k) if g["sid"] and g["kind"] == "agent" else None
            g.update(title="", session=bool(s), activity=0, cwd="", store="", thread=None,
                     app=app_name(g), can_stop=False, can_restart=False, reason="")
            if s:
                row = self.row(s)
                g.update(title=row["title"], activity=row["last"], cwd=row["cwd"],
                         store=project_store(row["cwd"], stores), thread=links.get(k))
            if g["kind"] == "agent":
                reason = stop_reason(g, self.L)
                if g["sid"] and sum(identity(x) == k for x in data["groups"]) > 1:
                    reason = self.L("Plusieurs processus partagent cette conversation.", "Several processes share this conversation.")
                g.update(can_stop=not reason, can_restart=not reason and bool(plan(s, homes)), reason=reason)
            if brief:
                g.pop("processes", None)
        if not brief:
            for k, stopped in reversed(list(self.recent.items())):
                s = sessions.get(k)
                if s and self.resumable(s, data["groups"]):
                    data["recent"].append(dict(self.row(s), stopped=stopped, can_resume=True))
        return data
