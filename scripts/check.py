#!/usr/bin/env python3
"""Run the release checks or a small feedback loop in a disposable home."""
import argparse
import os
from pathlib import Path
import socket
import subprocess
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
TESTS = ROOT / "tests"
FAST = ("test_checks", "test_brief.Brief.test_hook_matches_selected_session_without_regenerating_index",
        "test_brief.Brief.test_excludes_self_and_handles_ambiguous_and_missing_sessions",
        "test_diagnostics", "test_hooks26")


def run_suite(quick):
    sys.path.insert(0, str(TESTS))
    loader = unittest.TestLoader()
    tests = loader.loadTestsFromNames(FAST) if quick else loader.discover(str(TESTS))
    if not tests.countTestCases():
        print("No tests collected", file=sys.stderr)
        return 0
    result = unittest.TextTestRunner(verbosity=2).run(tests)
    executed = result.testsRun - len(result.skipped)
    return executed if result.wasSuccessful() and executed > 0 else 0


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--quick", action="store_true", help="Focused checks only. Not a release check.")
    args = parser.parse_args()
    os.chdir(ROOT)
    with tempfile.TemporaryDirectory(prefix="mem-check-") as tmp:
        for key in list(os.environ):
            if key.startswith(("MEM_", "CODEX_", "CLAUDE_", "ORCA_")) and key != "MEM_SMOKE_PORT":
                os.environ.pop(key)
        os.environ.update(HOME=tmp, USERPROFILE=tmp, MEM_NO_UI="1", PYTHONDONTWRITEBYTECODE="1")
        sys.dont_write_bytecode = True
        smoke_ok = True
        if not args.quick:
            if not os.environ.get("MEM_SMOKE_PORT"):
                with socket.socket() as sock:
                    sock.bind(("127.0.0.1", 0))
                    os.environ["MEM_SMOKE_PORT"] = str(sock.getsockname()[1])
            check = subprocess.run([sys.executable, "-B", str(TESTS / "smoke.py")],
                                   stdout=subprocess.PIPE, text=True, errors="replace")
            print(check.stdout, flush=True)
            smoke_ok = check.returncode == 0 and check.stdout.rstrip().endswith("all checks passed")
        count = run_suite(args.quick)
    if not (count and smoke_ok):
        print("Verification failed", file=sys.stderr)
        return 1
    print("MEM_CHECK_OK tests=%d" % count)
    return 0


if __name__ == "__main__":
    sys.exit(main())
