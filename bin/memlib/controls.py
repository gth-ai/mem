"""Loopback control actions. Only the server chooses executable, directory and process."""
import json
import os
from pathlib import Path
import secrets
import shlex
import signal
import subprocess
import tempfile
import time

from . import live, monitor, processes


def valid_request(headers, port):
    host = headers.get("Host", "")
    return (host in ("localhost:%d" % port, "127.0.0.1:%d" % port)
            and headers.get("Origin") == "http://" + host
            and headers.get("Sec-Fetch-Site", "same-origin") == "same-origin"
            and headers.get("X-Mem-Control") == "1"
            and headers.get("Content-Type", "").split(";")[0] == "application/json"
            and not headers.get("Transfer-Encoding"))


def terminal(plan):
    """Terminal.app needs a command document. Quote every argument, remove it before exec."""
    cwd, argv = plan
    fd, path = tempfile.mkstemp(prefix="mem-resume-", suffix=".command")
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as f:
            f.write('#!/bin/sh\n/bin/rm -f "$0"\ncd ' + shlex.quote(cwd) + ' || exit 1\n')
            f.write("exec " + shlex.join(argv) + "\n")
        os.chmod(path, 0o700)
        subprocess.run(["/usr/bin/open", "-b", "com.apple.Terminal", path], check=True,
                       timeout=5, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    except Exception:
        Path(path).unlink(missing_ok=True)
        raise


def _stopped(pid):
    try:
        os.kill(pid, 0)
    except ProcessLookupError:
        return True
    return False


def _members(group):
    return sorted((p["pid"], p["start"], p["ppid"], p["name"]) for p in group["processes"])


class Controls:
    def __init__(self, hub, script, lang):
        self.hub, self.script, self.lang = hub, script, lang
        self.store, self.L = hub.store, hub.L
        self.pending = {}

    def _changed(self):
        raise ValueError(self.L("La cible a changé. Actualise la liste avant de réessayer.",
                                "The target changed. Refresh before trying again."))

    def target(self, request):
        action = request.get("action")
        target = {"action": action}
        if action in ("start-monitor", "stop-monitor", "restart-monitor"):
            if set(request) != {"action"} or not processes.supported():
                self._changed()
            state = self.store.read(limit=0, alert_limit=0)
            if action == "stop-monitor" and not state["enabled"]:
                self._changed()
            if action == "start-monitor" and state["running"]:
                self._changed()
            target.update(enabled=state["enabled"], running=state["running"])
            return target
        if action == "resume":
            if set(request) != {"action", "agent", "sid"}:
                self._changed()
            k = request["agent"], request["sid"]
            if not all(isinstance(v, str) and v for v in k):
                self._changed()
        elif action in ("stop", "restart", "open"):
            if set(request) != {"action", "pid", "start", "sid"}:
                self._changed()
            if not all(type(request[f]) is int and request[f] > 1 for f in ("pid", "start")):
                self._changed()
            data = self.store.read(limit=0, alert_limit=0)
            g = next((g for g in data["groups"] if g["pid"] == request["pid"] and
                      g["start"] == request["start"] and g["sid"] == request["sid"]), None)
            if not g:
                self._changed()
            if action == "open":
                app = live.app_name(g)
                if not app:
                    self._changed()
                return dict(target, app=app)
            if g["kind"] != "agent" or not g["sid"]:
                self._changed()
            k = live.identity(g)
            target.update(pid=g["pid"], start=g["start"], project=g["project"], source=g["source"])
        else:
            self._changed()

        session = self.hub.scan(refresh=True).get(k)
        target.update(agent=k[0], sid=k[1], title=self.hub.row(session)["title"] if session else "",
                      last=session.get("last") if session else None)
        if action != "stop":
            launch = live.plan(session, self.hub.codex_homes())
            if not launch or self.hub.launched.get(k, 0) > time.monotonic():
                raise ValueError(self.L("Reprise indisponible ou déjà demandée.", "Resume unavailable or already requested."))
            target.update(launch=launch, project=monitor.project_name(launch[0]))

        rows = processes.snapshot()
        if not rows:
            self._changed()
        groups = [r for r in processes.groups(rows) if r["kind"] == "agent" and r["agent"] == k[0]]
        links = monitor.file_links(groups)
        matches = []
        unresolved = False
        for current in groups:
            name = monitor.key(current)
            hook = monitor._read(self.store.root / ("hook-" + name))
            sid = links.get(name, {}).get("sid")
            if hook.get("agent") == k[0] and hook.get("sid"):
                if sid and sid != hook["sid"] and k[1] in (sid, hook["sid"]):
                    self._changed()
                sid = sid or hook["sid"]
            if not sid:
                unresolved = True
            if sid == k[1]:
                matches.append(current)
        if action == "resume":
            if matches:
                raise ValueError(self.L("La session est déjà ouverte. Consulte En direct.",
                                        "That session is open. Check Live."))
            if unresolved:
                raise ValueError(self.L("Une autre session de cet agent reste à identifier. Vérifie En direct.",
                                        "Another session of this agent is unidentified. Check Live."))
            return target
        if len(matches) != 1 or monitor.key(matches[0]) != monitor.key(target):
            self._changed()
        fresh = matches[0]
        reason = live.stop_reason(dict(fresh, sid=k[1], source=g["source"]), self.L)
        if reason:
            raise ValueError(reason)
        pids = {p["pid"] for p in fresh["processes"]}
        if (os.getpid() in pids or os.getppid() in pids or
                any(p["ppid"] in pids and p["pid"] not in pids for p in rows)):
            raise ValueError(self.L("Un autre service ou agent dépend de cette session.",
                                    "Another service or agent depends on this session."))
        target["members"] = _members(fresh)
        target["busy"] = g["state"] == "active" or fresh["cpu"] >= 1
        return target

    def preview(self, request):
        target = self.target(request)
        now = time.monotonic()
        self.pending = {k: v for k, v in self.pending.items() if v[0] > now}
        if len(self.pending) >= 32:
            self.pending.pop(next(iter(self.pending)))
        token = secrets.token_urlsafe(30)
        self.pending[token] = (now + 90, dict(request), target)
        fields = ("action", "project", "agent", "busy", "title", "app", "pid")
        return dict({f: target[f] for f in fields if f in target}, token=token)

    def confirm(self, body):
        if (set(body) != {"token", "confirmed", "saved"} or not isinstance(body["token"], str)
                or body["confirmed"] is not True):
            self._changed()
        pending = self.pending.pop(body["token"], None)
        if not pending or pending[0] < time.monotonic():
            self._changed()
        _, request, previous = pending
        action = request["action"]
        if action in ("stop", "restart") and body["saved"] is not True:
            self._changed()
        target = self.target(request)
        if target != previous:
            self._changed()
        return self.apply(target)

    def apply(self, target):
        action = target["action"]
        if action.endswith("-monitor"):
            notify = monitor._read(self.store.enabled).get("notify", True)
            if action != "start-monitor" and not monitor.disable(self.store, restarting=action == "restart-monitor"):
                raise ValueError(self.L("Le collecteur termine son relevé.", "Collector is finishing a sample."))
            if action != "stop-monitor" and not monitor.enable(self.store, self.script, self.lang, notify):
                raise ValueError(self.L("Le collecteur n’a pas démarré.", "The collector did not start."))
            return {"ok": True}
        if action == "open":
            subprocess.run(["/usr/bin/open", "/Applications/" + target["app"] + ".app"],
                           check=True, timeout=5, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
            return {"ok": True}
        k = live.identity(target)
        if action in ("stop", "restart"):
            # File lookup can take seconds. Recheck the tree immediately before
            # signalling in case the CLI exited, forked or changed in that interval.
            rows = processes.snapshot()
            group = next((g for g in processes.groups(rows) if monitor.key(g) == monitor.key(target)), None)
            if (not group or group["kind"] != "agent" or group["agent"] != k[0]
                    or _members(group) != target["members"] or (not target["busy"] and group["cpu"] >= 1)):
                self._changed()
            pids = {p["pid"] for p in group["processes"]}
            if any(p["ppid"] in pids and p["pid"] not in pids for p in rows):
                self._changed()
            os.kill(target["pid"], signal.SIGTERM)
            for _ in range(40):
                if _stopped(target["pid"]):
                    break
                time.sleep(.1)
            else:
                self.store.request_sample()
                raise ValueError(self.L("Arrêt demandé, mais la sortie reste à confirmer. Aucun arrêt forcé ni relance.",
                                        "Exit is pending. No forced stop or restart."))
            self.hub.launched.pop(k, None)
            self.hub.recent[k] = time.time()
            if len(self.hub.recent) > 20:
                self.hub.recent.pop(next(iter(self.hub.recent)))
            self.store.request_sample()
        if action in ("restart", "resume"):
            try:
                terminal(target["launch"])
            except (OSError, subprocess.SubprocessError):
                raise ValueError(self.L("Impossible d’ouvrir Terminal. La conversation reste dans Activité.",
                                        "Terminal did not open. Find the conversation in Activity."))
            self.hub.launched[k] = time.monotonic() + 30
            self.hub.recent.pop(k, None)
            self.store.request_sample()
        return {"ok": True}
