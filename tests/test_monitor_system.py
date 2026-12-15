"""The system sampler never needs to sleep or start another process."""
import sys
import unittest
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "bin"))
from memlib import monitor_system as system


class SystemMetrics(unittest.TestCase):
    def setUp(self):
        clock = patch.object(system, "_previous", None)
        clock.start()
        self.addCleanup(clock.stop)

    def test_cpu_uses_deltas_and_handles_counter_reset(self):
        self.assertIsNone(system._cpu((60, 20)))
        self.assertEqual(system._cpu((70, 50)), 25.0)
        self.assertIsNone(system._cpu((70, 50)))
        self.assertIsNone(system._cpu((1, 10)))
        self.assertEqual(system._cpu((11, 10)), 100.0)
        self.assertEqual(system._cpu((11, 30)), 0.0)

    def test_mac_counts_resident_compressor_not_virtual_pages(self):
        vm = [0] * 38
        vm[3], vm[22], vm[32], vm[35], vm[36] = 8, 2, 10, 30, 900
        with patch.object(system.sys, "platform", "darwin"), \
                patch.object(system, "_mach", side_effect=[vm, (1, 2, 3, 4)]), \
                patch.object(system, "_sysctl", side_effect=[1 << 30, 7 << 20, 4]), \
                patch.object(system.os, "sysconf", return_value=16384, create=True):
            sample = system.sample()
        self.assertEqual(sample["ram_used"], 46 * 16384)
        self.assertEqual(sample["swap_used"], 7 << 20)
        self.assertEqual(sample["pressure"], "critical")
        self.assertEqual(system._previous, (7, 3))

    def test_linux_uses_available_memory_and_excludes_guest_cpu(self):
        mem = "MemTotal: 1000 kB\nMemFree: 1 kB\nSwapTotal: 100 kB\nSwapFree: 60 kB\n"
        with patch.object(system.sys, "platform", "linux"), \
                patch.object(system, "_linux_ticks", return_value=(1, 1)):
            for size, level in [(200, "normal"), (100, "warn"), (50, "critical")]:
                with patch.object(Path, "read_text", return_value=mem + f"MemAvailable: {size} kB\n"):
                    sample = system.sample()
                self.assertEqual(sample["ram_used"], (1000 - size) * 1024)
                self.assertEqual(sample["swap_used"], 40 * 1024)
                self.assertEqual(sample["pressure"], level)
        self.assertEqual(system._parse_ticks("cpu 150 20 30 400 40 2 3 5 100 20"), (210, 440))

    def test_unavailable_system_reports_unknown(self):
        with patch.object(system.sys, "platform", "linux"), \
                patch.object(Path, "read_text", side_effect=OSError), \
                patch.object(system, "_linux_ticks", side_effect=OSError):
            sample = system.sample()
        self.assertIsNone(sample["cpu"])
        self.assertEqual(sample["pressure"], "unknown")

    def test_missing_pressure_and_vm_counters_keep_cpu_and_swap(self):
        with patch.object(system.sys, "platform", "darwin"), \
                patch.object(system, "_mach", side_effect=[None, (4, 2, 3, 1)]), \
                patch.object(system, "_sysctl", side_effect=[1 << 30, 1 << 20, 0]):
            sample = system.sample()
        self.assertEqual(sample["pressure"], "unknown")
        self.assertEqual(sample["swap_used"], 1 << 20)
        self.assertEqual(system._previous, (7, 3))

    @unittest.skipUnless(sys.platform in ("darwin", "linux"), "unsupported host")
    def test_live_sample(self):
        data = system.sample()
        self.assertIsNone(data["cpu"])
        self.assertGreater(data["cores"], 0)
        self.assertGreater(data["ram_total"], 0)
        self.assertGreaterEqual(data["ram_used"], 0)
        self.assertLessEqual(data["ram_used"], data["ram_total"])
        self.assertGreaterEqual(data["swap_used"], 0)
        self.assertIn(data["pressure"], {"normal", "warn", "critical", "unknown"})
        self.assertIsNotNone(system._previous)
