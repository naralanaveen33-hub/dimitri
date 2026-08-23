"""
Unit tests for Dimitri Policy Engine.
"""

import os
import sys
import unittest

AGENT_DIR = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
if AGENT_DIR not in sys.path:
    sys.path.insert(0, AGENT_DIR)

from models import Incident, RecoveryAction
from policy import PolicyEngine


class TestPolicyEngine(unittest.TestCase):
    def setUp(self):
        self.policy = PolicyEngine()
        self.incident = Incident(
            incident_id="INC-2026-000001",
            service="test-app",
        )

    def test_approved_actions(self):
        # restart_container on test-app should be allowed
        decision = self.policy.evaluate_action(
            action=RecoveryAction.RESTART_CONTAINER,
            service="test-app",
            incident=self.incident,
        )
        self.assertTrue(decision.is_allowed)
        self.assertEqual(decision.reason, "ACTION_AUTHORIZED_BY_POLICY")

        # retry_health_check on test-app should be allowed
        decision = self.policy.evaluate_action(
            action=RecoveryAction.RETRY_HEALTH_CHECK,
            service="test-app",
            incident=self.incident,
        )
        self.assertTrue(decision.is_allowed)

    def test_rejected_unwhitelisted_service(self):
        decision = self.policy.evaluate_action(
            action=RecoveryAction.RESTART_CONTAINER,
            service="unauthorized-production-db",
            incident=self.incident,
        )
        self.assertFalse(decision.is_allowed)
        self.assertEqual(decision.reason, "SERVICE_NOT_WHITELISTED")

    def test_rejected_unwhitelisted_action(self):
        decision = self.policy.evaluate_action(
            action=RecoveryAction.NOOP,
            service="test-app",
            incident=self.incident,
        )
        self.assertFalse(decision.is_allowed)
        self.assertEqual(decision.reason, "ACTION_NOT_WHITELISTED")

    def test_rejected_malicious_service_injection(self):
        decision = self.policy.evaluate_action(
            action=RecoveryAction.RESTART_CONTAINER,
            service="test-app; rm -rf /",
            incident=self.incident,
        )
        self.assertFalse(decision.is_allowed)


if __name__ == "__main__":
    unittest.main()
