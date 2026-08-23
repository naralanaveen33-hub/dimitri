"""
Unit tests for Dimitri Recovery Verifier.
"""

import os
import sys
import unittest
from unittest.mock import MagicMock

AGENT_DIR = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
if AGENT_DIR not in sys.path:
    sys.path.insert(0, AGENT_DIR)

from config import AgentConfig
from models import Incident, IncidentStatus
from verifier import RecoveryVerifier


class TestRecoveryVerifier(unittest.TestCase):
    def setUp(self):
        self.config = AgentConfig(
            stability_period_seconds=0.01,
            test_app_url="http://test-app:8000",
            prometheus_url="http://prometheus:9090",
        )
        self.mock_client = MagicMock()
        self.verifier = RecoveryVerifier(
            agent_config=self.config, http_client=self.mock_client
        )
        self.incident = Incident(
            incident_id="INC-2026-000001",
            service="test-app",
        )

    def test_verify_recovery_success(self):
        # Health probe returns 200
        self.mock_client.get.return_value.status_code = 200
        self.mock_client.get.return_value.json.return_value = {
            "status": "healthy",
            "data": {"result": [{"value": [1234, "1"]}]},
        }

        result = self.verifier.verify_recovery(self.incident)
        self.assertTrue(result.is_recovered)
        self.assertEqual(self.incident.status, IncidentStatus.RESOLVED)

    def test_verify_recovery_probe_failure_under_max_attempts(self):
        # Health probe returns 503 while attempts < 3
        self.incident.recovery_attempts = 1
        self.mock_client.get.return_value.status_code = 503

        result = self.verifier.verify_recovery(self.incident)
        self.assertFalse(result.is_recovered)
        self.assertEqual(self.incident.status, IncidentStatus.RECOVERING)

    def test_verify_recovery_probe_failure_at_max_attempts(self):
        # Health probe returns 503 when attempts == 3
        self.incident.recovery_attempts = 3
        self.mock_client.get.return_value.status_code = 503

        result = self.verifier.verify_recovery(self.incident)
        self.assertFalse(result.is_recovered)
        self.assertEqual(self.incident.status, IncidentStatus.ESCALATED)


if __name__ == "__main__":
    unittest.main()
