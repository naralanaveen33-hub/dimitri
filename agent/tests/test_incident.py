"""
Unit tests for Dimitri Incident Models & Lifecycle.
"""

import os
import sys
import unittest

AGENT_DIR = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
if AGENT_DIR not in sys.path:
    sys.path.insert(0, AGENT_DIR)

from models import FailureType, Incident, IncidentSeverity, IncidentStatus, RecoveryAction


class TestIncidentModel(unittest.TestCase):
    def test_incident_state_machine_and_audit_trail(self):
        incident = Incident(
            incident_id="INC-2026-000001",
            service="test-app",
            failure_type=FailureType.APPLICATION_UNHEALTHY,
            severity=IncidentSeverity.HIGH,
            status=IncidentStatus.DETECTED,
        )
        self.assertEqual(incident.status, IncidentStatus.DETECTED)
        self.assertEqual(len(incident.audit_trail), 0)

        # Transition to DIAGNOSING
        incident.transition_to(
            new_status=IncidentStatus.DIAGNOSING,
            event_type="diagnosis_completed",
            details={"root_cause": "503_probe_fail"},
        )
        self.assertEqual(incident.status, IncidentStatus.DIAGNOSING)
        self.assertEqual(len(incident.audit_trail), 1)

        # Transition to RECOVERING
        incident.recovery_action = RecoveryAction.RESTART_CONTAINER
        incident.recovery_attempts = 1
        incident.transition_to(
            new_status=IncidentStatus.RECOVERING,
            event_type="recovery_started",
        )
        self.assertEqual(incident.status, IncidentStatus.RECOVERING)

        # Transition to RESOLVED
        incident.transition_to(
            new_status=IncidentStatus.RESOLVED,
            event_type="incident_resolved",
            result="HEALTH_RESTORED",
        )
        self.assertEqual(incident.status, IncidentStatus.RESOLVED)
        self.assertIsNotNone(incident.resolved_at)
        self.assertEqual(len(incident.audit_trail), 3)


if __name__ == "__main__":
    unittest.main()
