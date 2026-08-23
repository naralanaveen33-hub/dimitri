"""
Integration unit tests for Dimitri IncidentManager Workflow.
"""

import os
import sys
import tempfile
import unittest
from unittest.mock import MagicMock

AGENT_DIR = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
if AGENT_DIR not in sys.path:
    sys.path.insert(0, AGENT_DIR)

from config import AgentConfig
from incident import IncidentManager
from models import IncidentStatus, RecoveryAction
from monitor import HealthCheckResult
from policy import PolicyEngine
from remediation import RemediationEngine
from storage import SQLiteIncidentStorage
from verifier import RecoveryVerifier


class TestIncidentManagerWorkflow(unittest.TestCase):
    def setUp(self):
        self.temp_dir = tempfile.TemporaryDirectory()
        self.db_path = os.path.join(self.temp_dir.name, "workflow_incidents.db")
        self.storage = SQLiteIncidentStorage(self.db_path)
        self.config = AgentConfig(
            max_recovery_attempts=3,
            cooldown_seconds=0.01,
            stability_period_seconds=0.05,
            sqlite_db_path=self.db_path,
        )
        self.policy_engine = PolicyEngine()
        self.mock_client = MagicMock()
        self.remediation = RemediationEngine(
            agent_config=self.config, http_client=self.mock_client
        )
        self.verifier = RecoveryVerifier(
            agent_config=self.config, http_client=self.mock_client
        )
        self.manager = IncidentManager(
            agent_config=self.config,
            storage=self.storage,
            policy_engine=self.policy_engine,
            remediation_engine=self.remediation,
            verifier=self.verifier,
        )

    def tearDown(self):
        self.temp_dir.cleanup()

    def test_complete_successful_healing_cycle(self):
        # 1. Simulate failure detected
        health_fail = HealthCheckResult(
            is_healthy=False,
            status_code=503,
            failure_reason="Simulated failure",
            detection_source="http_probe",
        )

        # Mock recovery helper POST response -> 200 OK
        self.mock_client.post.return_value.status_code = 200
        self.mock_client.post.return_value.json.return_value = {
            "status": "restarted",
            "message": "Container restarted",
        }

        # Mock verifier GET /health response -> 200 OK
        self.mock_client.get.return_value.status_code = 200
        self.mock_client.get.return_value.json.return_value = {
            "status": "healthy",
            "data": {"result": [{"value": [1234, "1"]}]},
        }

        incident = self.manager.handle_failure(health_fail)
        self.assertEqual(incident.status, IncidentStatus.RESOLVED)
        self.assertEqual(incident.recovery_action, RecoveryAction.RESTART_CONTAINER)
        self.assertEqual(incident.recovery_attempts, 1)

        # Check DB persistence
        stored = self.storage.get_incident(incident.incident_id)
        self.assertIsNotNone(stored)
        self.assertEqual(stored.status, IncidentStatus.RESOLVED)

    def test_escalation_on_exhausted_retries(self):
        health_fail = HealthCheckResult(
            is_healthy=False,
            status_code=503,
            failure_reason="Unrecoverable crash",
            detection_source="http_probe",
        )

        # Mock recovery helper failure
        self.mock_client.post.return_value.status_code = 500
        self.mock_client.post.return_value.text = "Internal error"
        self.mock_client.get.return_value.status_code = 503

        # Attempt 1
        inc1 = self.manager.handle_failure(health_fail)
        self.assertEqual(inc1.recovery_attempts, 1)

        # Attempt 2
        inc2 = self.manager.handle_failure(health_fail)
        self.assertEqual(inc2.recovery_attempts, 2)

        # Attempt 3 -> Escalation
        inc3 = self.manager.handle_failure(health_fail)
        self.assertEqual(inc3.recovery_attempts, 3)
        self.assertEqual(inc3.status, IncidentStatus.ESCALATED)


if __name__ == "__main__":
    unittest.main()
