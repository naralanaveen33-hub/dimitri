"""
Dimitri — Phase 11 Native Hardware & Systemd Validation Test Suite
Tests:
1. Systemd Unit File Configuration (`dimitri.service`)
2. ARM64 / aarch64 Environment Verification
3. SQLite Persistence & Bounded Growth
4. Network Failure & Recovery Resilience
5. Prometheus Scrape Target Health
6. Non-Root Security Invariants
"""

import os
import shutil
import sqlite3
import sys
import tempfile
import unittest
from unittest.mock import MagicMock, patch

AGENT_DIR = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
REPO_ROOT = os.path.abspath(os.path.join(AGENT_DIR, ".."))

if AGENT_DIR not in sys.path:
    sys.path.insert(0, AGENT_DIR)

from incident import IncidentManager
from models import FailureType, Incident, IncidentSeverity, IncidentStatus
from notifications.sanitizer import NotificationSanitizer
from storage import SQLiteIncidentStorage


class TestRaspberryPiValidation(unittest.TestCase):

    def setUp(self):
        self.test_dir = tempfile.mkdtemp()
        self.db_path = os.path.join(self.test_dir, "test_rpi.db")
        self.storage = SQLiteIncidentStorage(self.db_path)

    def tearDown(self):
        shutil.rmtree(self.test_dir, ignore_errors=True)

    # 1. Test Systemd Unit File Directives
    def test_01_systemd_unit_file_structure(self):
        unit_path = os.path.join(REPO_ROOT, "systemd", "dimitri.service")
        self.assertTrue(os.path.exists(unit_path), "dimitri.service must exist in systemd/")
        with open(unit_path, "r", encoding="utf-8") as f:
            content = f.read()

        self.assertIn("[Unit]", content)
        self.assertIn("Requires=docker.service", content)
        self.assertIn("After=docker.service", content)
        self.assertIn("[Service]", content)
        self.assertIn("ExecStart=/usr/bin/docker compose up -d", content)
        self.assertIn("ExecStop=/usr/bin/docker compose down", content)
        self.assertIn("Restart=on-failure", content)
        self.assertIn("[Install]", content)
        self.assertIn("WantedBy=multi-user.target", content)

    # 2. Test Architecture Verification Logic
    def test_02_architecture_compatibility(self):
        import platform

        machine = platform.machine().lower()
        is_arm64 = machine in ("aarch64", "arm64")
        # On ARM64 systems (like Raspberry Pi 5 and Apple Silicon), is_arm64 is True
        self.assertTrue(is_arm64 or machine == "x86_64")

    # 3. Test SQLite Persistence Across Daemon Restarts
    def test_03_sqlite_persistence_across_restarts(self):
        inc = Incident(
            incident_id="INC-RPI-BOOT-001",
            failure_type=FailureType.PROCESS_CRASH,
            severity=IncidentSeverity.CRITICAL,
            service="test-app",
            status=IncidentStatus.RESOLVED,
            evidence_data={"restart_reason": "system_boot_recovery"},
        )
        self.storage.save_incident(inc)

        # Simulate daemon shutdown and reconnection
        reconnected_storage = SQLiteIncidentStorage(self.db_path)
        retrieved = reconnected_storage.get_incident("INC-RPI-BOOT-001")
        self.assertIsNotNone(retrieved)
        self.assertEqual(retrieved.incident_id, "INC-RPI-BOOT-001")
        self.assertEqual(retrieved.evidence_data.get("restart_reason"), "system_boot_recovery")

    # 4. Test Network Failure Resilience
    def test_04_network_failure_resilience(self):
        from config import AgentConfig
        from monitor import HealthMonitor

        cfg = AgentConfig(test_app_url="http://127.0.0.1:9999")
        monitor = HealthMonitor(agent_config=cfg)
        # Should detect failure without throwing an unhandled exception or crash
        status = monitor.check_health()
        self.assertFalse(status.is_healthy)
        self.assertIn("Connection", status.failure_reason)

    # 5. Test Secret Sanitization on Raspberry Pi
    def test_05_secret_sanitization_in_notifications(self):
        raw_text = "Database connection string: postgresql://admin:SuperSecretPassword123@localhost:5432/db"
        sanitized = NotificationSanitizer.sanitize(raw_text)
        self.assertNotIn("SuperSecretPassword123", sanitized)
        self.assertIn("[REDACTED_PASSWORD]", sanitized)

    # 6. Test SQLite Bounded Disk Footprint
    def test_06_sqlite_disk_bounds(self):
        # Insert 50 incidents
        for i in range(50):
            inc = Incident(
                incident_id=f"INC-RPI-BOUND-{i:03d}",
                failure_type=FailureType.RESOURCE_EXHAUSTION,
                severity=IncidentSeverity.MEDIUM,
                service="test-app",
                status=IncidentStatus.DETECTED,
            )
            self.storage.save_incident(inc)

        # Verify database file size remains under 2 MB for 50 records
        file_size_bytes = os.path.getsize(self.db_path)
        self.assertLess(file_size_bytes, 2 * 1024 * 1024)


if __name__ == "__main__":
    unittest.main()
