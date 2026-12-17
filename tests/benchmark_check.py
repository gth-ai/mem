"""Optional handover equivalence and check timings on fictional homes.

    old=$(mktemp -d)
    git archive v2.4.0 bin | tar -x -C "$old"
    python3 tests/benchmark_check.py --baseline "$old"
    python3 tests/benchmark_check.py --accented

The optional baseline compares 30 CLI briefs and 30 real startup hooks.
Compare full responses, count injected text only for hooks and replace the
temporary home with ~ for normalized sizes. Timings use a warm filesystem
cache, nearest-rank p95 and a fresh catalog per in-process invocation.
"""
import argparse
from collections import defaultdict
from functools import partial
import json
import math
import os
from pathlib import Path
import runpy
from statistics import median
import sys
from time import perf_counter
from unittest.mock import patch

import test_mem
from test_brief import Brief

CLI = test_mem.CLI
CHECK = ["--use", "modify", "--target", "staging", "--json"]


def timed(fn, *args):
    start = perf_counter()
    output = fn(*args)
    return output, (perf_counter() - start) * 1000


def timings(samples):
    return dict(n=len(samples), median_ms=round(median(samples), 4),
                p95_ms=round(sorted(samples)[math.ceil(.95 * len(samples)) - 1], 4))


class Compare(Brief):
    """Keep the existing 30-case matrix and all of its safety assertions."""

    def compare(self, baseline):
        self.samples = defaultdict(list)
        # Write handovers using the old release. Read the same files from both.
        with patch.object(test_mem, "CLI", baseline):
            self.assertEqual(self.mem("--version").strip(), "mem 2.4.0")
            self.test_continuity_matrix()
        results = {}
        for action in ("brief", "hook"):
            lengths = self.samples[action, "bytes"]
            self.assertGreaterEqual(len(lengths), 30)
            results[action] = dict(identical=len(lengths), total_bytes=sum(lengths),
                                   normalized_bytes=sum(self.samples[action, "normalized"]),
                                   max_bytes=max(lengths), max_chars=max(self.samples[action, "chars"]),
                                   baseline=timings(self.samples[action, "baseline"]),
                                   candidate=timings(self.samples[action, "candidate"]))
        return results

    def brief(self, *filters):
        # Use a local guide so the two installations emit identical paths.
        self.hub.mkdir(parents=True, exist_ok=True)
        (self.hub / "README.md").touch()
        self.memories.mkdir(exist_ok=True)
        (self.memories / "legacy.md").write_text(
            "---\nkind: decision\nstate: retired\ndescription: SHIP_UNSAFE\n---\n", encoding="utf8")
        receiver = "codex" if self.home.name.startswith("claude-") else "claude"
        versions = [("baseline", test_mem.CLI), ("candidate", CLI)]
        if len(self.samples["brief", "bytes"]) % 2:
            versions.reverse()
        outputs = {}
        for action, args in [("brief", ("resume", "--brief", *filters)), ("hook", ("hook", receiver))]:
            pair = {}
            for label, path in versions:
                with patch.object(test_mem, "CLI", path):
                    pair[label], ms = timed(self.mem, *args)
                self.samples[action, label].append(ms)
            self.assertEqual(pair["baseline"], pair["candidate"], self.home.name + " " + action)
            text = pair["candidate"]
            if action == "hook":
                text = json.loads(text)["hookSpecificOutput"]["additionalContext"]
            outputs[action] = text
            self.samples[action, "bytes"].append(len(text.encode("utf8")))
            normalized = text.replace(str(self.home), "~").replace(self.home.as_posix(), "~")
            self.samples[action, "normalized"].append(len(normalized.encode("utf8")))
            self.samples[action, "chars"].append(len(text))
        self.assertLessEqual(len(outputs["brief"]), 900)
        self.assertLessEqual(len(outputs["hook"]), 2600)
        self.assertIn(outputs["brief"].strip(), outputs["hook"])
        self.assertIn("retired", outputs["hook"])
        self.assertNotIn("SHIP_UNSAFE", outputs["hook"])
        return outputs["brief"]


def check_benchmark(box, accented):
    box.use("check")
    env = {k: v for k, v in os.environ.items() if not k.startswith(("MEM_", "CLAUDE_", "CODEX_"))}
    env.update(HOME=str(box.home), USERPROFILE=str(box.home), MEM_HUB=str(box.hub),
               MEM_LANG="en", MEM_NO_UI="1", MEM_AGENT="test")
    with patch.dict(os.environ, env, clear=True):
        mem = runpy.run_path(str(CLI))
        folder = box.memories
        folder.mkdir()
        padding = "Testé sur copie locale. " * 25 if accented else "Tested on a local copy. " * 26
        body = "Rate limit: 100 requests per minute\n\n" + padding
        for i in range(100):
            name = "seuil" if i == 0 else "note-%02d" % i
            fields = dict(name=name, description="100 requests per minute", kind="decision",
                          state="verified", source="Trace #%02d" % i, memory_id="%032x" % (i + 1),
                          scope="staging", origin="trace-%02d" % i, source_revision="r1")
            text = mem["qualification"].render("", fields, body=body)
            (folder / (name + ".md")).write_text(text, encoding="utf8")

        names = ["seuil"] + ["note-%02d" % i for i in range(1, 10)]

        def batch():
            cache = {}
            return [mem["check_note"](str(folder), name, "modify", "staging", cache=cache) for name in names]

        # Separate the cost of reading one file, resolving it in a fresh
        # project catalog and running the complete decision check.
        reads = [
            ("raw", partial(mem["raw_memory"], str(folder / "seuil.md"))),
            ("managed", partial(mem["managed_note"], str(folder), "seuil")),
            ("check", partial(mem["check_note"], str(folder), "seuil", "modify", "staging")),
            ("check_10", batch),
        ]
        samples = defaultdict(list)
        for i in range(101):
            for label, fn in reads:
                mem["catalog"].cache_clear()
                result, ms = timed(fn)
                if label.startswith("check"):
                    rows = result if label == "check_10" else [result]
                    for row in rows:
                        box.assertEqual((row["level"], row["reason"]), ("verify", "evidence"))
                else:
                    box.assertEqual(result["qualification"]["state"], "verified")
                if i:  # discard the warm-up round
                    samples[label].append(ms)
            reads.reverse()

        # All CLI measurements include Python startup. --version skips
        # argument parser construction, so it is only a startup reference.
        for _ in range(20):
            _, start = timed(box.mem, "--version")
            samples["cli_version"].append(start)
            for label, group in [("cli_check", names[:1]), ("cli_check_10", names)]:
                out, ms = timed(partial(box.mem, "check", *group, *CHECK, code=2))
                data = json.loads(out)
                rows = data["items"] if len(group) > 1 else [data]
                box.assertEqual([r["level"] for r in rows], ["verify"] * len(group))
                samples[label].append(ms)
        files = list(folder.glob("*.md"))
        box.assertEqual(len(files), 100)
        return dict(notes=len(files), accented=accented, total_bytes=sum(p.stat().st_size for p in files),
                    times={name: timings(values) for name, values in samples.items()})


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--baseline", type=Path, help="path to the extracted 2.4.0 tree")
    parser.add_argument("--accented", action="store_true", help="use accented French filler in check fixtures")
    args = parser.parse_args()
    result = {"python": sys.version.split()[0]}
    sandbox = Compare()
    sandbox.setUp()
    try:
        result["candidate"] = sandbox.mem("--version").strip()
        if args.baseline:
            result["handovers"] = sandbox.compare(args.baseline.resolve() / "bin" / "mem")
        result["check"] = check_benchmark(sandbox, args.accented)
    finally:
        sandbox.doCleanups()
    print(json.dumps(result, indent=2))


if __name__ == "__main__":
    main()
