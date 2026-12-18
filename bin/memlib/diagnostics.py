"""Static checks only. Report fixed labels and counts, never file contents or paths."""
import json
import os
import re


def read(path):
    if not os.path.lexists(path):
        return None
    if os.path.isfile(path):
        with open(path, encoding="utf-8") as stream:
            return stream.read()
    raise ValueError("not a regular file")


def block(text, wanted, begin, end, version):
    if text is None:
        return "missing"
    starts, stops = text.count(begin), text.count(end)
    if starts > 1 or stops > 1:
        return "duplicate"
    if not starts and not stops:
        return "missing"
    if starts != stops or text.index(begin) > text.index(end):
        return "malformed"
    if not re.search(re.escape(begin) + r" v" + re.escape(version) + r"\s", text):
        return "outdated"
    return "ok" if text == wanted else "changed"


def hook(text, kind, command):
    """Only count executable entries under the event the agent actually runs."""
    if text is None:
        return "missing"
    data = json.loads(text)
    source = data.get("memoire-partagee" if kind == "agy" else "hooks", {})
    groups = source.get("SessionStart", [])
    if not isinstance(groups, list):
        return "malformed"
    found = 0
    custom_matcher = False
    for group in groups:
        entries = [group] if kind == "agy" else group.get("hooks", [])
        if not isinstance(entries, list):
            return "malformed"
        for entry in entries:
            supplied = entry.get("command", "")
            if supplied == command:
                if entry.get("type") != "command" or entry.get("disabled") or group.get("disabled"):
                    return "conflict"
                # Do not evaluate user-provided regular expressions. Flag unfamiliar
                # selectors for review instead of assuming they cover startup.
                if group.get("matcher") not in (None, "", "*", ".*", "startup", "startup|resume|clear"):
                    custom_matcher = True
                found += 1
            elif isinstance(supplied, str) and re.search(r'''(?:^|[/\\\s])mem["']?\s+hook\s+\w+''', supplied):
                return "conflict"
    if found > 1:
        return "duplicate"
    if not found:
        # The installer recognizes this string anywhere. A comment, a different
        # event or an escaped command there must not give a false green result.
        if command in text or json.dumps(command)[1:-1] in text:
            return "conflict"
        return "missing"
    if data.get("disableAllHooks") is True:
        return "disabled"
    return "matcher" if custom_matcher else "ok"


class Report:
    def __init__(self, mode, release):
        self.mode = mode
        self.release = release
        self.checks = []

    def add(self, component, status, *, optional=False, **details):
        severity = "info"
        if status in ("conflict", "duplicate", "malformed", "unreadable"):
            severity = "error"
        elif status in ("matcher", "overlap", "too_large", "approval", "disabled"):
            severity = "warning"
        elif status in ("missing", "outdated", "changed") and not optional and self.mode != "install":
            severity = "error"
        self.checks.append(dict(component=component, status=status, severity=severity, **details))

    def emit(self, as_json, L):
        ok = all(r["severity"] != "error" for r in self.checks)
        if as_json:
            print(json.dumps(dict(version=self.release, mode=self.mode, read_only=True, ok=ok,
                                  checks=self.checks), ensure_ascii=False))
            return 0 if ok else 1
        print(L("Simulation de l’installation, aucune écriture.", "Install preview, no writes.")
              if self.mode == "install" else
              L("Diagnostic statique, sans écriture ni lecture des sessions.",
                "Static checks, no writes or session reads."))
        labels = {
            "ok": "OK",
            "missing": L("manquant", "missing"),
            "absent": L("sans objet", "not applicable"),
            "disabled": L("désactivé", "disabled"),
            "unreadable": L("illisible", "unreadable"),
            "outdated": L("ancienne version", "outdated"),
            "changed": L("contenu différent", "content differs"),
            "duplicate": L("doublon", "duplicate"),
            "malformed": L("structure incorrecte", "malformed"),
            "conflict": L("conflit à vérifier", "conflict to review"),
            "matcher": L("vérifier le filtre de démarrage", "check startup matcher"),
            "overlap": L("plusieurs sources possibles au démarrage", "startup sources may overlap"),
            "too_large": L("risque de troncature", "may be truncated"),
            "approval": L("approbation à vérifier", "check approval"),
            "skipped": L("hors sélection", "not selected"),
            "create": L("créer", "create"),
            "update": L("mettre à jour", "update"),
            "refresh": L("actualiser l’index et les liens", "refresh index and links"),
            "conditional": L("relancer si la version active diffère", "restart if running a different build"),
            "external": L("enregistrer via la commande externe si disponible", "register via external CLI if available"),
            "keep": L("conserver", "keep"),
        }
        for row in self.checks:
            flag = {"error": "!", "warning": "?", "info": " "}[row["severity"]]
            label = labels[row["status"]]
            if "action" in row:
                label += " → " + labels[row["action"]]
            print("%s %-27s %s" % (flag, row["component"], label))
        return 0 if ok else 1
