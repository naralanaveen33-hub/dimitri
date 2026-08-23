#!/usr/bin/env python3
"""
Unit tests for Dimitri System Diagnostic and Status Collector (Phase 1).
"""

import io
import json
import os
import sys
import unittest
from unittest.mock import MagicMock, mock_open, patch

# Add scripts directory to module search path
SCRIPTS_DIR = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "scripts"))
if SCRIPTS_DIR not in sys.path:
    sys.path.insert(0, SCRIPTS_DIR)

import status  # type: ignore # noqa: E402


class TestStatusCollector(unittest.TestCase):
    """Test suite for system status collector functions."""

    def test_get_hostname_non_empty(self):
        """Ensure hostname is retrieved and non-empty."""
        hostname = status.get_hostname()
        self.assertIsInstance(hostname, str)
        self.assertTrue(len(hostname) > 0)

    def test_get_os_info_structure(self):
        """Verify operating system info dictionary contains expected keys."""
        os_info = status.get_os_info()
        self.assertIn("system", os_info)
        self.assertIn("distribution", os_info)
        self.assertIn("kernel", os_info)
        self.assertIn("architecture", os_info)
        self.assertIsInstance(os_info["system"], str)
        self.assertIsInstance(os_info["architecture"], str)

    def test_get_os_info_linux_proc_os_release(self):
        """Verify parsing of /etc/os-release on Linux (Raspberry Pi OS)."""
        mock_os_release = (
            'PRETTY_NAME="Debian GNU/Linux 12 (bookworm)"\n'
            'NAME="Debian GNU/Linux"\n'
            'VERSION_ID="12"\n'
            'VERSION="12 (bookworm)"\n'
            'ID=debian\n'
        )
        with patch("os.path.exists", side_effect=lambda path: path == "/etc/os-release"):
            with patch("builtins.open", mock_open(read_data=mock_os_release)):
                with patch("platform.system", return_value="Linux"):
                    with patch("platform.release", return_value="6.6.20+rpt-rpi-2712"):
                        with patch("platform.machine", return_value="aarch64"):
                            os_info = status.get_os_info()
                            self.assertEqual(
                                os_info["distribution"], "Debian GNU/Linux 12 (bookworm)"
                            )
                            self.assertEqual(os_info["kernel"], "6.6.20+rpt-rpi-2712")
                            self.assertEqual(os_info["architecture"], "aarch64")

    def test_get_cpu_info(self):
        """Verify CPU logical cores count is positive integer."""
        cpu_info = status.get_cpu_info()
        self.assertIn("logical_cores", cpu_info)
        self.assertIsInstance(cpu_info["logical_cores"], int)
        self.assertGreaterEqual(cpu_info["logical_cores"], 1)

    def test_get_memory_info_linux_proc_meminfo(self):
        """Verify memory calculation against simulated /proc/meminfo."""
        mock_meminfo = (
            "MemTotal:        8148992 kB\n"
            "MemFree:         4123456 kB\n"
            "MemAvailable:    5678912 kB\n"
            "Buffers:          234567 kB\n"
            "Cached:          1234567 kB\n"
        )
        with patch("os.path.exists", side_effect=lambda path: path == "/proc/meminfo"):
            with patch("builtins.open", mock_open(read_data=mock_meminfo)):
                mem_info = status.get_memory_info()
                # 8148992 * 1024 bytes = 8344567808 bytes = ~7.77 GB
                self.assertEqual(mem_info["total_bytes"], 8148992 * 1024)
                self.assertEqual(mem_info["available_bytes"], 5678912 * 1024)
                self.assertGreater(mem_info["total_gb"], 7.0)
                self.assertGreaterEqual(mem_info["used_percent"], 0.0)
                self.assertLessEqual(mem_info["used_percent"], 100.0)

    def test_get_memory_info_fallback(self):
        """Verify fallback when /proc/meminfo does not exist and not on Darwin."""
        with patch("os.path.exists", return_value=False):
            with patch("platform.system", return_value="UnknownOS"):
                mem_info = status.get_memory_info()
                self.assertGreater(mem_info["total_bytes"], 0)
                self.assertEqual(mem_info["used_percent"], 0.0)

    def test_get_disk_info_real(self):
        """Verify real disk info returns valid metrics."""
        disk_info = status.get_disk_info("/")
        self.assertIn("total_bytes", disk_info)
        self.assertIn("free_bytes", disk_info)
        self.assertIn("used_bytes", disk_info)
        self.assertIn("used_percent", disk_info)
        self.assertGreater(disk_info["total_bytes"], 0)
        self.assertGreaterEqual(disk_info["used_percent"], 0.0)
        self.assertLessEqual(disk_info["used_percent"], 100.0)

    def test_get_disk_info_invalid_path_error_handling(self):
        """Verify error handling on non-existent disk path."""
        disk_info = status.get_disk_info("/non_existent_path_xyz_12345")
        # Should gracefully return error dictionary rather than raising an uncaught exception
        if "error" in disk_info:
            self.assertIsInstance(disk_info["error"], str)
            self.assertEqual(disk_info["total_bytes"], 0)

    def test_get_uptime_linux_proc(self):
        """Verify uptime parsing from /proc/uptime."""
        mock_uptime = "123456.78 456789.01\n"
        with patch("os.path.exists", side_effect=lambda path: path == "/proc/uptime"):
            with patch("builtins.open", mock_open(read_data=mock_uptime)):
                uptime_sec = status.get_uptime_seconds()
                self.assertEqual(uptime_sec, 123456.78)

    def test_format_duration(self):
        """Verify duration conversion."""
        self.assertEqual(status.format_duration(None), "Unknown")
        self.assertEqual(status.format_duration(45), "0m 45s")
        self.assertEqual(status.format_duration(125), "2m 5s")
        self.assertEqual(status.format_duration(3665), "1h 1m 5s")
        self.assertEqual(status.format_duration(90061), "1d 1h 1m 1s")

    def test_collect_system_status_json_serializable(self):
        """Verify collected status dictionary is JSON serializable."""
        data = status.collect_system_status()
        json_output = json.dumps(data)
        self.assertIsInstance(json_output, str)
        parsed = json.loads(json_output)
        self.assertEqual(parsed["hostname"], data["hostname"])
        self.assertEqual(parsed["python_version"], data["python_version"])

    def test_cli_execution_human_and_json(self):
        """Verify CLI main() execution with and without --json flag."""
        # Test default table output
        with patch("sys.argv", ["status.py"]):
            with patch("sys.stdout", new_callable=io.StringIO) as mock_out:
                ret = status.main()
                self.assertEqual(ret, 0)
                self.assertIn("DIMITRI SELF-HEALING SERVER", mock_out.getvalue())

        # Test JSON output
        with patch("sys.argv", ["status.py", "--json"]):
            with patch("sys.stdout", new_callable=io.StringIO) as mock_out:
                ret = status.main()
                self.assertEqual(ret, 0)
                json_data = json.loads(mock_out.getvalue())
                self.assertIn("hostname", json_data)
                self.assertIn("os", json_data)


if __name__ == "__main__":
    unittest.main()
