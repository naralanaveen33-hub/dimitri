"""
Unit tests for Dimitri Remediation Engine.
"""

import os
import sys
import unittest
from unittest.mock import MagicMock

AGENT_DIR = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
if AGENT_DIR not in sys.path:
    sys.path.insert(0, AGENT_DIR)

from config import AgentConfig
from models import Incident, IncidentStatus, RecoveryAction
from remediation import RemediationEngine


class TestRemediationEngine(unittest.TestCase):
    def setUp(self):
        self.config = AgentConfig(
            max_recovery_attempts=3,
            cooldown_seconds=0.01,
            recovery_helper_url="http://recovery-helper:8080",
        )
        self.mock_client = MagicMock()
        self.remediation = RemediationEngine(
            agent_config=self.config, http_client=self.mock_client
        )
        self.incident = Incident(
            incident_id="INC-2026-000001",
            service="test-app",
        )

    def test_restart_container_success(self):
        self.mock_client.post.return_value.status_code = 200
        self.mock_client.post.return_value.json.return_value = {
            "status": "restarted",
            "message": "Restarted",
        }

        result = self.remediation.execute_recovery(
            incident=self.incident, action=RecoveryAction.RESTART_CONTAINER
        )
        self.assertTrue(result.success)
        self.assertEqual(self.incident.recovery_attempts, 1)
        self.assertEqual(self.incident.status, IncidentStatus.VERIFYING)

    def test_max_attempts_exceeded_escalation(self):
        self.incident.recovery_attempts = 3
        result = self.remediation.execute_recovery(
            incident=self.incident, action=RecoveryAction.RESTART_CONTAINER
        )
        self.assertFalse(result.success)
        self.assertEqual(self.incident.status, IncidentStatus.ESCALATED)
        self.assertIn("exceeded", result.message)


if __name__ == "__main__":
    unittest.main()
