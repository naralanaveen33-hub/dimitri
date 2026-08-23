"""
Unit tests for Dimitri Agent Storage Layer (SQLite).
"""

import os
import sys
import tempfile
import unittest

AGENT_DIR = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
if AGENT_DIR not in sys.path:
    sys.path.insert(0, AGENT_DIR)

from models import FailureType, Incident, IncidentSeverity, IncidentStatus, RecoveryAction
from storage import SQLiteIncidentStorage


class TestSQLiteStorage(unittest.TestCase):
    def setUp(self):
        self.temp_dir = tempfile.TemporaryDirectory()
        self.db_path = os.path.join(self.temp_dir.name, "test_incidents.db")
        self.storage = SQLiteIncidentStorage(self.db_path)

    def tearDown(self):
        self.temp_dir.cleanup()

    def test_next_incident_id(self):
        id1 = self.storage.next_incident_id()
        self.assertTrue(id1.startswith("INC-"))
        self.assertEqual(id1[-6:], "000001")

    def test_save_and_retrieve_incident(self):
        incident_id = self.storage.next_incident_id()
        incident = Incident(
            incident_id=incident_id,
            service="test-app",
            failure_type=FailureType.APPLICATION_UNHEALTHY,
            severity=IncidentSeverity.HIGH,
            status=IncidentStatus.DETECTED,
            description="Test failure",
        )
        incident.transition_to(
            new_status=IncidentStatus.DIAGNOSING,
            event_type="diagnosis_started",
            details={"test": 123},
        )
        self.storage.save_incident(incident)

        retrieved = self.storage.get_incident(incident_id)
        self.assertIsNotNone(retrieved)
        self.assertEqual(retrieved.incident_id, incident_id)
        self.assertEqual(retrieved.status, IncidentStatus.DIAGNOSING)
        self.assertEqual(len(retrieved.audit_trail), 1)
        self.assertEqual(retrieved.audit_trail[0].event_type, "diagnosis_started")

    def test_get_active_incident(self):
        self.assertIsNone(self.storage.get_active_incident("test-app"))

        incident = Incident(
            incident_id="INC-2026-000001",
            service="test-app",
            status=IncidentStatus.RECOVERING,
        )
        self.storage.save_incident(incident)

        active = self.storage.get_active_incident("test-app")
        self.assertIsNotNone(active)
        self.assertEqual(active.incident_id, "INC-2026-000001")

        # Resolve incident
        incident.transition_to(IncidentStatus.RESOLVED, "resolved")
        self.storage.save_incident(incident)

        self.assertIsNone(self.storage.get_active_incident("test-app"))


if __name__ == "__main__":
    unittest.main()
