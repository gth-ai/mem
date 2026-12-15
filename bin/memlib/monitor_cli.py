"""CLI for the local monitor. Web confirmations are handled separately in controls.py."""
import argparse
import datetime
import hashlib
import json
import os
import signal
import sys
import time

from . import monitor, processes


def parser(sub, L):
    p = sub.add_parser("monitor", help=L("observer les sessions en direct", "monitor live sessions"),
                       description=L("Relevés locaux facultatifs. Sans argument, afficher le dernier relevé.",
                                     "Optional local sampling. With no arguments, show the latest snapshot."))
    ops = ("status", "start", "stop", "inspect", "history", "alerts", "close")
    p.add_argument("action", choices=ops, default="status", nargs="?")
    p.add_argument("pid", type=int, nargs="?", help=L("processus racine pour inspect ou close", "root PID for inspect or close"))
    p.add_argument("--json", action="store_true")
    p.add_argument("--purge", action="store_true", help=L("effacer les relevés avec stop", "delete samples with stop"))
    p.add_argument("--quiet", action="store_true", help=L("start sans notifications macOS", "start without macOS notifications"))
    p.add_argument("-n", type=int, default=None, help=L("derniers relevés ou alertes", "latest samples or alerts"))
    p.add_argument("--saved", action="store_true", help=L("confirmer que le travail est sauvegardé", "confirm work is saved"))
    p.add_argument("--confirm", help=L("identifiant donné par l’aperçu de fermeture", "identity from the close preview"))
    p.add_argument("--worker", action="store_true", help=argparse.SUPPRESS)


def clock(ts):
    return datetime.datetime.fromtimestamp(ts).strftime("%H:%M:%S") if ts else "-"


def size(n):
    return "%.1f" % (n / monitor.GIB)


def status(data, L):
    if not data["supported"]:
        return L("Suivi disponible sur macOS et Linux.", "Monitoring requires macOS or Linux.")
    if not data["enabled"]:
        return L("Suivi désactivé. Démarrer avec mem monitor start.", "Monitoring is off. Run mem monitor start.")
    if not data["running"]:
        return L("Relevé indisponible. Vérifier avec mem monitor start.", "No fresh sample. Check with mem monitor start.")
    s = data["system"]
    cpu = "%.1f%%" % s["cpu"] if s["cpu"] is not None else "-"
    pressure = {"normal": L("normale", "normal"), "warn": L("élevée", "warning"),
                "critical": L("critique", "critical")}.get(s["pressure"], "?")
    return (L("%s   CPU %s   RAM %s/%s Gio   Swap %s Gio   Pression %s",
              "%s   CPU %s   RAM %s/%s GiB   Swap %s GiB   Pressure %s")
            % (clock(data["ts"]), cpu, size(s["ram_used"]), size(s["ram_total"]), size(s["swap_used"]), pressure))


def label(g, L):
    return {"claude": "Claude Code", "codex": "Codex", "agy": "Antigravity", "model": L("Modèle local", "Local model"),
            "gemini": "Gemini CLI", "grok": "Grok", "openclaw": "OpenClaw", "hermes": "Hermes",
            "orca": "Orca", "orbstack": "OrbStack"}.get(g["agent"], g["processes"][0]["name"] if g.get("processes") else "-")


def table(groups, L):
    states = {"idle": L("peu actif", "quiet"), "active": L("actif", "active"),
              "unknown": L("à mesurer", "unknown"), "suspect": L("à vérifier", "review")}
    kinds = {"agent": "agent", "unassigned": L("isolé", "unassigned"), "shared": L("partagé", "shared")}
    print(L("    PID  AGENT           TYPE         RSS Mio     CPU  ÉTAT         PROJET",
            "    PID  AGENT           TYPE         RSS MiB     CPU  STATE        PROJECT"))
    for g in groups:
        print("%7d  %-15s %-11s %8.1f %6.1f%%  %-12s %s" %
              (g["pid"], label(g, L), kinds[g["kind"]], g["rss"]/1048576, g["cpu"], states[g["state"]], g["project"]))


def close_token(group, issued):
    identity = [issued, group["agent"], group["sid"], monitor.key(group), group["quiet_since"]]
    digest = hashlib.sha256(json.dumps(identity).encode()).hexdigest()[:16]
    return "%s-%s" % (issued, digest)


def closure(group, args, L, store):
    """Explicit dry run, identity-bound confirmation, fresh ancestry and activity check."""
    now = int(time.time())
    if sys.platform != "darwin":
        raise ValueError(L("La fermeture contrôlée est disponible sur macOS.", "Controlled close requires macOS."))
    hook = monitor._read(store.root / ("hook-" + monitor.key(group)))
    if (hook.get("sid") != group["sid"] or hook.get("agent") != group["agent"] or
            hook.get("ts", now) > group["quiet_since"] or group["kind"] != "agent" or group["source"] != "hook" or not group["sid"] or
            group["pid"] <= 1 or group["start"] <= 0 or group["state"] != "idle" or
            now - group["quiet_since"] < monitor.QUIET):
        raise ValueError(L("Fermeture refusée. Seule une session identifiée au démarrage et calme depuis 30 min est admissible.",
                           "Close declined. Requires a session identified by a startup hook and quiet for 30 min."))
    rows = processes.snapshot()
    live = next((g for g in processes.groups(rows) if monitor.key(g) == monitor.key(group)), None)
    original = {(p["pid"], p["start"], p["ppid"], p["name"]) for p in group["processes"]}
    if (not live or live["kind"] != "agent" or live["agent"] != group["agent"] or live["cpu"] >= 1 or
            original != {(p["pid"], p["start"], p["ppid"], p["name"]) for p in live["processes"]}):
        raise ValueError(L("Le processus a changé ou travaille.", "Process changed or busy."))
    members = {p["pid"] for p in live["processes"]}
    if (live["processes"][0]["name"] != group["agent"] or
            os.getpid() in members or os.getppid() in members or
            any(p["ppid"] in members and p["pid"] not in members for p in rows) or
            any(p["name"] not in ("MCP", "node_repl", "codedb", "codex-code-mode-host", "uv", "uvx", "npm", "npx")
                for p in live["processes"] if p["pid"] != live["pid"])):
        raise ValueError(L("Session appelante ou processus enfants à vérifier.", "Caller session or children need review."))
    if args.confirm is None and not args.saved:
        table([group], L)
        print(L("Aperçu. Vérifier la session %s et sauvegarder le travail avant de demander sa fermeture.",
                "Preview. Review session %s and save your work before requesting termination.") % group["sid"])
        print("mem monitor close %d --saved --confirm %s" % (group["pid"], close_token(group, now)))
        return
    stamp = (args.confirm or "").split("-")[0]
    if (not args.saved or not stamp.isascii() or not stamp.isdigit() or len(stamp) > 12 or
            not 0 <= now - int(stamp) <= 120 or args.confirm != close_token(group, int(stamp)) or
            hook != monitor._read(store.root / ("hook-" + monitor.key(group)))):
        raise ValueError(L("Confirmation manquante ou périmée.", "Missing or stale confirmation."))
    os.kill(group["pid"], signal.SIGTERM)
    print(L("Fermeture demandée pour le PID %d.", "Termination requested for PID %d.") % group["pid"])


def run(args, hub, script, lang, L):
    store = monitor.Store(hub)
    action = args.action
    if args.worker:
        if processes.supported() and store.enabled.exists():
            monitor.worker(store, lang)
        return 0
    if ((action in ("inspect", "close")) != (args.pid is not None) or
            (args.purge and action != "stop") or
            (args.pid is not None and args.pid <= 0) or (args.n is not None and args.n < 1) or
            (action != "close" and (args.saved or args.confirm is not None)) or
            (action == "close" and args.json) or (args.quiet and action != "start")):
        raise ValueError(L("Arguments incompatibles. Voir mem monitor --help.", "Invalid arguments. See mem monitor --help."))
    if action == "start":
        if not monitor.enable(store, script, lang, not args.quiet):
            print(status(store.read(), L), file=sys.stderr)
            return 1
    if action == "stop":
        if not monitor.disable(store, args.purge):
            raise ValueError(L("Arrêt en attente.", "Stop pending."))
    limit = -1 if args.json and action in ("status", "start", "stop") else 0
    if action == "history":
        limit = args.n or (-1 if args.json else 30)
    alerts = (args.n or -1) if action == "alerts" else (100 if args.json else 0)
    data = store.read(details=action == "history" and args.json, limit=limit, alert_limit=alerts)
    result = data
    if args.pid:
        result = next((g for g in data["groups"] if g["pid"] == args.pid), None)
        if not result:
            raise ValueError(L("PID absent du dernier relevé.", "PID not in the latest sample."))
    if action in ("history", "alerts"):
        result = data[action]
    if args.json:
        print(json.dumps(result, ensure_ascii=False))
    elif action == "close":
        closure(result, args, L, store)
    elif action == "inspect":
        table([result], L)
        if result.get("host"):
            print(L("Lancé depuis ", "Launched from ") + result["host"])
        print(L("Session %s   Source %s   Dernière activité %s", "Session %s   Source %s   Last activity %s") %
              (result["sid"] or "-", result["source"], clock(result["last"])))
        print(L("    PID    PPID  RSS Mio     CPU  PROCESSUS", "    PID    PPID  RSS MiB     CPU  PROCESS"))
        for p in result["processes"]:
            print("%7d %7d %8.1f %6.1f%%  %s" % (p["pid"], p["ppid"], p["rss"]/1048576, p["cpu"], p["name"]))
    elif action == "history":
        print(L("HEURE      PRESSION   RAM Gio  SWAP Gio  AGENTS   AGENT LE PLUS LOURD (RSS)",
                "TIME       PRESSURE   RAM GiB  SWAP GiB  AGENTS   LARGEST AGENT (RSS)"))
        for x in result:
            top = x.get("largest")
            desc = ("%s  %s  PID %d  %s %s" % (label(top, L), top["project"], top["pid"], size(top["rss"]), L("Gio", "GiB"))) if top else "-"
            print("%s   %-9s %7s %9s %7d   %s" % (clock(x["ts"]), x["pressure"], size(x["ram_used"]),
                  size(x["swap_used"]), x["count"], desc))
    elif action == "alerts":
        if not result:
            print(L("Aucune alerte sur 24 h.", "No alerts in 24 h."))
        for a in result:
            print(clock(a["ts"]), a["code"], a["tools"] if a["code"] == "accumulation" else a["pid"] or "",
                  a["agent"], a["project"])
    else:
        print(status(data, L))
        if data["running"]:
            table(data["groups"], L)
            print(L("Processus auxiliaires", "Helper processes"), data["system"].get("tools", "-"),
              "   ", L("Alertes sur 24 h", "Alerts in 24 h"), data.get("alert_count", 0))
    return 0
