"""Bounded handovers. Keep complete statements and their provenance together."""
import os
import re

from . import threads

LIMIT = 899  # leave space for the CLI newline
SESSION_ID = re.compile(r"[A-Za-z0-9][A-Za-z0-9._:-]{0,127}")


def window(path, head=64 * 1024, tail=448 * 1024):
    """For a large transcript, give the usual parser whole lines from both ends.
    None means the entire file fits. Never parse a message split at the boundary.
    """
    if os.path.getsize(path) <= head + tail:
        return None
    with open(path, "rb") as stream:
        first = stream.read(head).rpartition(b"\n")[0]
        stream.seek(-tail, os.SEEK_END)
        last = stream.read(tail).partition(b"\n")[2]
    return (first + b"\n" + last).decode("utf8", "replace").splitlines()


def render(session, record, note, users, answers, *, partial, nearby, everywhere, L, clean, ago, agents):
    """Prefer an explicit handoff, preserve the request and mark incomplete context.

    Free text is quoted as history. Extracting isolated lines from an answer could
    discard a qualification earlier in the same message. Never infer a decision.
    """
    head = []
    sid = session["id"] if session else ""
    if session:
        head.extend((agents[session["agent"]], ago(session["last"])))
    if record:
        head.extend((clean(record["name"]), L(*threads.STATUS[record["status"]])))
    if not session or not (users or answers):
        head.append(L("Sans transcription", "No transcript"))
    if session and SESSION_ID.fullmatch(sid) and clean(sid) == sid:
        command = "mem resume " + ("--all " if everywhere else "") + "--id " + sid
    elif record and re.fullmatch(r"[a-z0-9][a-z0-9_-]{0,63}", record["name"]) and clean(record["name"]) == record["name"]:
        command = "mem resume --thread " + record["name"] + " --full"
    else:
        command = "mem sessions" if session else "mem handoff"
        partial = True

    header = " · ".join(head)
    if len(header) > 150:
        header = L("Relais", "Handoff")
        partial = True
    if nearby:
        header += L("\nAutre session proche. Vérifier le sujet.", "\nOther session nearby. Check the topic.")
    warning = L("Détail requis avant action.", "Details required before action.")
    source = "`" + command + "`"
    used = len(header) + len(source) + len(warning) + 2
    lines = []

    def include(label, text, ref=""):
        nonlocal used, partial
        # Skip the entire item if its source or qualification would be lost.
        line = label + " · " + clean(text)
        if ref and ref != sid:
            line += " [" + clean(ref) + "]"
        if used + len(line) + 1 > LIMIT:
            partial = True
            return
        lines.append(line)
        used += len(line) + 1

    rows = threads.summary(record) if record else {}
    if note:
        ts, author, body = note
        include(L("Relais", "Handoff") + " (" + ago(ts) + ")", body, agents.get(author, author))
    elif not (record and (rows.get("next") or rows.get("blocker") or record["status"] == "done")):
        partial = True
    if session and not users:
        partial = True
    for key in ("blocker", "note", "decision", "next", "goal", "doing"):
        for item in rows.get(key, []):
            include(L(*threads.FIELDS[key]), item["value"], item["source"] or item["agent"])
    if users:
        if len(users) > 1:
            include(L("Début", "Start"), users[0][1])
        if len(users) <= 4:
            for _, text in users[1:-1]:
                include(L("Précision", "Follow-up"), text)
        include(L("Demande", "Request"), users[-1][1])
    for key in ("done", "files"):
        for item in rows.get(key, []):
            include(L(*threads.FIELDS[key]), item["value"], item["source"] or item["agent"])

    # An up-to-date handoff can stand in for earlier exchanges. Otherwise avoid
    # presenting the last answer as complete when older constraints are missing.
    stamp = max(note[0] + 60 if note else 0, record["updates"][-1]["ts"] if record else 0)
    if session and (stamp < session["last"] or len(users) > 4):
        partial = True
    if answers:
        include(L("Réponse passée", "Past reply"), answers[-1][1])
    return "\n".join([header, (warning + " " if partial else "") + source] + lines)
