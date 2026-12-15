"""OrbStack measurements are tested without launching Docker."""
from concurrent.futures import ThreadPoolExecutor
import os
from pathlib import Path
import subprocess
import sys
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "bin"))
from memlib import containers as c


class ContainerMeasurements(unittest.TestCase):
    def fake(self, owner, attr, *args, **kwargs):
        patcher = patch.object(owner, attr, *args, **kwargs)
        self.addCleanup(patcher.stop)
        return patcher.start()

    def setUp(self):
        self.fake(c, "_cache", None)
        self.fake(sys, "platform", "darwin")
        self.fake(Path, "home", return_value=Path("/local home"))
        self.socket = self.fake(Path, "is_socket", return_value=True)
        self.file = self.fake(os.path, "isfile", return_value=True)
        self.fake(os, "access", return_value=True)
        self.clock = self.fake(c.time, "monotonic", return_value=42)
        self.run = self.fake(subprocess, "run", return_value=subprocess.CompletedProcess(
            [], 0, "dev-2\t101.34%\t900KiB / 32GiB\ndb\t0.00%\t3.25 MB / 8GB\n"
                   "dev-1\t101.34%\t1.5GiB / 2GiB\nempty\t0%\t0B / 0B\n"))

    def test_read_only_command_no_context_and_sorted_measurements(self):
        with patch.dict(os.environ, DOCKER_CONTEXT="remote", DOCKER_HOST="tcp://remote"):
            result = c.snapshot()
        self.assertEqual(result, [
            dict(name="dev-1", cpu=101.34, rss=3 * 2**29),
            dict(name="dev-2", cpu=101.34, rss=900 * 1024),
            dict(name="db", cpu=0, rss=3250000), dict(name="empty", cpu=0, rss=0)])
        cmd, opts = self.run.call_args.args[0], self.run.call_args.kwargs
        self.assertEqual(cmd, ["/usr/local/bin/docker", "--host",
                               "unix://" + str(Path("/local home/.orbstack/run/docker.sock")), "stats",
                               "--no-stream", "--format", "{{.Name}}\t{{.CPUPerc}}\t{{.MemUsage}}"])
        self.assertEqual(opts["timeout"], 6)
        self.assertFalse(opts.get("shell"))
        self.assertFalse(any(k.startswith("DOCKER_") for k in opts["env"]))

    def test_fallback_executable_and_empty_snapshot(self):
        self.file.side_effect = lambda path: path == "/opt/homebrew/bin/docker"
        self.run.return_value.stdout = ""
        self.assertEqual(c.snapshot(), [])
        self.assertEqual(self.run.call_args.args[0][0], "/opt/homebrew/bin/docker")

    def test_concurrent_requests_reuse_but_cannot_modify_cached_result(self):
        with ThreadPoolExecutor(max_workers=4) as pool:
            results = list(pool.map(lambda _: c.snapshot(), range(8)))
        results[0][0]["cpu"] = 999
        self.clock.return_value += 29
        self.assertEqual(c.snapshot()[0]["cpu"], 101.34)
        self.run.assert_called_once()
        self.clock.return_value += 1
        c.snapshot()
        self.assertEqual(self.run.call_count, 2)

    def test_timeout_nonzero_and_malformed_output_are_cached_failures(self):
        self.run.side_effect = [subprocess.TimeoutExpired("docker", 6),
                                subprocess.CompletedProcess([], 1, "", "private error"),
                                subprocess.CompletedProcess([], 0, "invalid\tNaN%\t0B / 1GB")]
        for i in range(3):
            for _ in range(2):
                with self.assertRaisesRegex(OSError, "^OrbStack unavailable$"):
                    c.snapshot()
            self.assertEqual(self.run.call_count, i+1)
            self.clock.return_value += 30

    def test_unsupported_platform_missing_cli_or_socket_never_start_docker(self):
        for platform, cli, socket in [("linux", True, True), ("darwin", False, True),
                                      ("darwin", True, False)]:
            self.file.return_value = cli
            self.socket.return_value = socket
            with patch.object(sys, "platform", platform), self.assertRaises(OSError):
                c.snapshot()
            self.clock.return_value += 30
        self.run.assert_not_called()
