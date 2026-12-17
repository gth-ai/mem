"""Point-in-time advice for one action. Never dereference note content."""
from collections import defaultdict
import hashlib
import json
import os
import re
import stat

from . import corrections, history, quality
from .qualification import PROVENANCE

USES = ("explain", "test", "modify", "publish", "delete")
MAX_BYTES = 8 * 1024 * 1024


def file_revision(path, L):
    """Only the CLI can supply a path. Reject devices, pipes, links and changing files."""
    def signature(st):
        if not stat.S_ISREG(st.st_mode) or st.st_size > MAX_BYTES:
            raise ValueError
        # Compare each clock through the same interface before and after reading.
        # On Windows, path and handle queries can expose different ctime values.
        identity = (st.st_dev, st.st_ino, st.st_size, st.st_mtime_ns)
        return identity, st.st_ctime_ns

    try:
        initial = os.lstat(path)
        before = signature(initial)
        flags = os.O_RDONLY | getattr(os, "O_BINARY", 0) | getattr(os, "O_NOFOLLOW", 0) | getattr(os, "O_NONBLOCK", 0)
        with os.fdopen(os.open(path, flags), "rb") as stream:
            opened = signature(os.fstat(stream.fileno()))
            if opened[0] != before[0]:
                raise ValueError
            data = stream.read(MAX_BYTES + 1)
            if len(data) != initial.st_size or signature(os.fstat(stream.fileno())) != opened:
                raise ValueError
        if signature(os.lstat(path)) != before:
            raise ValueError
    except (ValueError, OSError):
        raise ValueError(L("Preuve illisible ou instable. Choisir un fichier ordinaire de 8 Mio maximum, sans lien.",
                           "Evidence unavailable or changing. Select a regular file up to 8 MiB, no symlink.")) from None
    return "sha256:" + hashlib.sha256(data).hexdigest()


def validate(name, use, target, observed_target, observed_revision, observed_origin, expect, L, redact):
    args = (name, use, target, observed_target, observed_revision, observed_origin, expect)
    if (any(not isinstance(v, str) or v != v.strip() or len(v) > (255 if i == 0 else 120)
            or not v.isprintable() or redact(v) != v for i, v in enumerate(args))
            or use not in USES or not name or name.startswith(".") or "/" in name or "\\" in name
            or (expect and not re.fullmatch(r"[a-f0-9]{64}", expect))):
        raise ValueError(L("Paramètres de contrôle invalides ou sensibles.", "Invalid or sensitive check parameters."))


def claims(item):
    # The summary used in handovers can contain a different claim from the body.
    claim = item.get("claim", "")
    return claim + "\n" + item["body"] if claim else item["body"]


def conflicts(catalog, scope):
    """Limit the existing audit heuristic to active claims in the same scope."""
    facts = defaultdict(set)
    for group in catalog.names.values():
        for item in group:
            q = item["qualification"]
            if q["scope"] == scope and corrections.active(item):
                for key, value in quality.assertions(claims(item)):
                    if key not in quality.IGNORED_KEYS:
                        facts[key].add(value)
    return {key for key, values in facts.items() if len(values) > 1}


def assess(catalog, m, use, target, observed_target, observed_revision, observed_origin, expect, cache):
    L = catalog.L
    q = m["qualification"]
    state = q["state"]
    light = use in ("explain", "test")
    current = m["stem"]
    parts = [m["path"], history.digest(m["text"]), use, target]
    advice = {
        "explain": L("Garder la date, le périmètre et les réserves.", "Keep the date, scope and caveats."),
        "test": L("Limiter l’essai à une copie isolée, sans effet externe.",
                  "Limit the test to an isolated copy with no external effects."),
        "modify": L("Vérifier l’état réel et l’autorisation du changement.",
                    "Check live state and permission to make the change."),
        "publish": L("Vérifier le public, la confidentialité et le droit de diffusion.",
                     "Check audience, confidentiality and publication rights."),
        "delete": L("Confirmer la cible, la récupération possible et l’autorisation de supprimer.",
                    "Confirm the target, recovery options and permission to delete."),
    }[use]

    def result(level, reason, message, step=""):
        stamp = history.digest(json.dumps(parts))
        if expect and level != "stop" and stamp != expect:
            level, reason = "stop", "changed"
            message = L("Le contexte du contrôle a changé.", "Check context changed.")
            step = L("Relire la fiche et refaire le contrôle.", "Reread the note and check again.")
        return dict(name=m["stem"], current=current, level=level, reason=reason, message=message,
                    next=step or advice, fingerprint=stamp, state=state,
                    **{key: q[key] for key in PROVENANCE})

    if state == "superseded":
        replacement = catalog.current(q["memory_id"])
        current = replacement["stem"] if replacement else ""
        return result("context" if light else "stop", state,
                      L("Fiche remplacée. Historique uniquement.", "Superseded. History only."),
                      L("Relire la fiche actuelle.", "Read the current note.") if current else
                      L("Vérifier le remplacement.", "Check the replacement."))
    if state not in ("verified", "unverified") or not m["text"].strip() or "\ufffd" in m["text"]:
        label = {"expired": ("expirée", "expired"), "retired": ("retirée", "retired"),
                 "changed": ("modifiée", "changed"), "disputed": ("contestée", "disputed")}
        return result("context" if light else "stop", state if state in label else "invalid",
                      L("Fiche %s. Historique uniquement.", "%s note. History only.") %
                      L(*label.get(state, ("invalide", "Invalid"))),
                      L("Retrouver une source actuelle.", "Find a current source."))
    if light:
        if q["kind"] == "hypothesis":
            return result("context", "hypothesis", L("Hypothèse à vérifier.", "Hypothesis to check."))
        return result("context", state, L("Contexte historique uniquement.", "Historical context only.")
                      if state == "verified" else L("Contexte non vérifié.", "Unverified context."))
    if not target:
        return result("verify", "target", L("Cible inconnue.", "Unknown target."),
                      L("Préciser la cible avant d’agir.", "Identify the target before acting."))
    if observed_target and observed_target != target:
        return result("stop", "target_changed", L("La cible observée diffère.", "Observed target differs."),
                      L("Revoir la cible effective.", "Recheck the actual target."))
    if q["scope"] and target != q["scope"]:
        return result("stop", "scope", L("Hors périmètre. Cette fiche couvre %s.", "Out of scope. This note covers %s.") % q["scope"],
                      L("Chercher la règle de la cible.", "Find the rule for this target."))
    if q["kind"] == "hypothesis":
        return result("verify", "hypothesis", L("Une hypothèse reste à vérifier.", "A hypothesis still needs verification."),
                      L("Tester sur une copie isolée.", "Test on an isolated copy."))
    content = claims(m)
    for match in corrections.LINKS.finditer(content):
        other = catalog.unique(match[1].strip().removesuffix(".md"))
        if (not other or not catalog.identifiable(other) or not corrections.active(other)
                or not other["text"].strip() or "\ufffd" in other["text"]):
            return result("verify", "link", L("Renvoi absent, ambigu ou inactif.", "Missing, ambiguous or inactive link."),
                          L("Vérifier si la décision dépend de ce lien.", "Check whether this link matters to the decision."))
        parts.append(history.digest(other["text"]))
    keys = {k for k, _ in quality.assertions(content) if k not in quality.IGNORED_KEYS}
    if keys and q["scope"] not in cache:
        cache[q["scope"]] = conflicts(catalog, q["scope"])
    if keys and keys & cache[q["scope"]]:
        return result("verify", "conflict", L("Contradiction possible dans ce périmètre.", "Possible conflict in this scope."),
                      L("Comparer les affirmations à la source.", "Compare the claims against their source."))
    if state != "verified":
        return result("verify", state, L("Fiche non vérifiée.", "Unverified note."),
                      L("Contrôler la source puis réviser la fiche.", "Check the source and review the note."))
    if any(not q[key] for key in PROVENANCE):
        return result("verify", "provenance", L("Provenance ou périmètre incomplet.", "Incomplete provenance or scope."),
                      L("Établir le périmètre, l’origine et sa révision.", "Establish scope, origin and revision."))
    if (observed_origin and observed_origin != q["origin"]) or (observed_revision and observed_revision != q["source_revision"]):
        return result("stop", "source_changed", L("L’origine ou sa révision diffère.", "Origin or revision differs."),
                      L("Relire la source et réviser la fiche.", "Reread the source and review the note."))
    if not all((observed_origin, observed_revision, observed_target)):
        return result("verify", "evidence", L("La fiche seule ne confirme pas l’état actuel.", "The note alone cannot confirm the current state."),
                      L("Relever directement l’origine, sa révision et la cible. ",
                        "Observe the origin, revision and target directly. ") + advice)
    return result("matched", "matched", L("Les relevés fournis concordent. Aucune autorisation accordée.",
                                          "Supplied observations match. No permission granted."))
