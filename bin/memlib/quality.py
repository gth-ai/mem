"""Conservative, explainable review signals. No edits, guessing or automatic cleanup."""
from collections import defaultdict
import os
import re
import time
from .retrieval import normalize, tokens


IGNORED_KEYS = frozenset(("date", "type", "author", "auteur", "description", "note", "name", "exemple", "example"))


def assertions(body):
    body = re.sub(r"(?ms)^\x60\x60\x60.*?^\x60\x60\x60[ \t]*$", "", body)
    for line in normalize(body).splitlines():
        line = line.strip(" -#*\t.")
        pair = re.fullmatch(r"([\w][\w ._-]{0,56}?)(?:\s*[:=]\s*| (?:est|is|are|sera) )(.{1,90})", line)
        if pair and not pair[2].startswith(("//", "[[")):
            if pair[1].strip() in ("voir aussi", "see also", "sources", "references", "liens", "links", "related"):
                continue
            yield pair[1].strip(), pair[2].strip()
            continue
        pair = re.fullmatch(r"(.{2,50}?) (enabled|disabled|active|desactive|obligatoire|interdit)", line)
        if pair:
            yield pair[1], pair[2]
        elif re.search(r"\b(?:never |ne pas |toujours |always )", line):
            yield re.sub(r"\b(?:never |ne pas |toujours |always )", "", line), bool(re.search(r"never |ne pas ", line))


def audit(stores, parse, days=180, scope=None):
    rows = []
    names = defaultdict(set)
    for st in stores:
        for path in st["files"]:
            names[normalize(os.path.basename(path)[:-3])].add(st["dir"])
    for st in stores:
        if scope is not None and st["dir"] not in scope:
            continue
        facts, exact, nearby = defaultdict(dict), {}, []
        for path in st["files"]:
            m = parse(path)
            body = m["body"]
            try:
                age = int((time.time() - os.path.getmtime(path)) // 86400)
            except OSError:
                continue
            review = m.get("qualification", {})
            state = review.get("state")
            if review.get("notice") and (state != "superseded" or not review.get("target")):
                rows.append(dict(kind="correction", path=path, detail=review["notice"]))
            if state in ("changed", "expired", "disputed", "invalid"):
                rows.append(dict(kind="qualification", path=path, detail=state))
            if age >= days and state not in ("retired", "superseded", "expired"):
                rows.append(dict(kind="stale", path=path, detail=str(age) + " d"))
            if state in ("retired", "superseded"):
                continue
            for link in sorted(set(re.findall(r"\[\[([^\]|#\n]{1,120})(?:[|#][^\]\n]*)?\]\]", body))):
                targets = names.get(normalize(link.strip()).removesuffix(".md"), set())
                if st["dir"] not in targets and len(targets) != 1:
                    rows.append(dict(kind="ambiguous" if targets else "broken", path=path, detail=link))
            canonical = " ".join(normalize(body).split())
            if not canonical:
                continue
            if canonical in exact:
                rows.append(dict(kind="duplicate", path=path, other=exact[canonical]))
            else:
                exact[canonical] = path
                words = set(tokens(canonical))
                if len(words) >= 10:
                    for other, other_words in nearby:
                        if len(words & other_words) / len(words | other_words) >= 0.86:
                            rows.append(dict(kind="similar", path=path, other=other))
                            break
                    nearby.append((path, words))
            for key, value in assertions(body):
                if key in IGNORED_KEYS:
                    continue
                conflict = next((p for v, p in facts[key].items() if v != value and p != path), None)
                if conflict:
                    rows.append(dict(kind="conflict", path=path, other=conflict, detail=key))
                facts[key][value] = path
    return rows
