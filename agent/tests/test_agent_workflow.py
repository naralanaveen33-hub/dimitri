"""
Integration unit tests for Dimitri IncidentManager Workflow (Phase 6).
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
from diagnostics.diagnosis import CodeDiagnosisEngine
from incident import IncidentManager
from models import FailureType, IncidentStatus, RecoveryAction
from monitor import HealthCheckResult
from patching.ai_provider import MockAIProvider
from patching.patch_engine import PatchEngine
from patching.patch_validator import PatchValidator
from policy import PolicyEngine
from remediation import RemediationEngine
from storage import SQLiteIncidentStorage
from verifier import RecoveryVerifier


class TestIncidentManagerWorkflow(unittest.TestCase):
    def setUp(self):
        self.temp_dir = tempfile.TemporaryDirectory()
        self.db_path = os.path.join(self.temp_dir.name, "workflow_incidents.db")
        self.app_dir = os.path.join(self.temp_dir.name, "app")
        os.makedirs(self.app_dir, exist_ok=True)

        # Create dummy main.py in app_dir
        with open(os.path.join(self.app_dir, "main.py"), "w") as f:
            f.write("def func():\n    user_account_balances = {}\n    _ = user_account_balances['target_account_id']\n")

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
        self.diagnosis_engine = CodeDiagnosisEngine(source_root=self.app_dir)
        self.mock_ai = MockAIProvider(mode="valid_patch")
        self.patch_engine = PatchEngine(
            ai_provider=self.mock_ai,
            validator=PatchValidator(),
            app_source_root=self.app_dir,
        )
        self.manager = IncidentManager(
            agent_config=self.config,
            storage=self.storage,
            policy_engine=self.policy_engine,
            remediation_engine=self.remediation,
            verifier=self.verifier,
            diagnosis_engine=self.diagnosis_engine,
            patch_engine=self.patch_engine,
        )

    def tearDown(self):
        self.temp_dir.cleanup()

    def test_complete_code_error_diagnostic_and_patching_workflow(self):
        # Simulate code exception detected
        sample_tb = (
            f'Traceback (most recent call last):\n'
            f'  File "{os.path.join(self.app_dir, "main.py")}", line 3, in func\n'
            f'    _ = user_account_balances[\'target_account_id\']\n'
            f'KeyError: \'target_account_id\''
        )
        code_fail = HealthCheckResult(
            is_healthy=False,
            status_code=500,
            failure_reason="Application Exception: KeyError - 'target_account_id'",
            detection_source="application_error_buffer",
            is_code_error=True,
            error_payload={
                "exception_type": "KeyError",
                "message": "'target_account_id'",
                "traceback": sample_tb,
                "endpoint": "/test/error",
                "method": "POST",
            },
        )

        incident = self.manager.handle_failure(code_fail)

        # In Phase 6, code error incident should transition to PATCH_PROPOSED
        self.assertEqual(incident.failure_type, FailureType.APPLICATION_CODE_ERROR)
        self.assertEqual(incident.status, IncidentStatus.PATCH_PROPOSED)
        self.assertEqual(incident.exception_type, "KeyError")
        self.assertEqual(incident.source_file, "main.py")
        self.assertEqual(incident.confidence_category, "HIGH")
        self.assertIsNotNone(incident.patch_id)
        self.assertIsNotNone(incident.patch_branch)
        self.assertTrue(incident.patch_branch.startswith("fix/incident-"))
        self.assertIsNotNone(incident.patch_diff)
        self.assertEqual(incident.recovery_attempts, 0)  # No container restarts executed!

        # Check audit trail has all Phase 5 and Phase 6 lifecycle stages
        event_types = [e.event_type for e in incident.audit_trail]
        self.assertIn("code_error_detected", event_types)
        self.assertIn("code_diagnosis_started", event_types)
        self.assertIn("evidence_collected", event_types)
        self.assertIn("diagnosis_formulated", event_types)
        self.assertIn("repair_plan_generated", event_types)
        self.assertIn("waiting_for_repair", event_types)
        self.assertIn("patch_generation_started", event_types)
        self.assertIn("patch_validation_started", event_types)
        self.assertIn("patch_validated_and_committed", event_types)

        # Check DB persistence
        stored = self.storage.get_incident(incident.incident_id)
        self.assertIsNotNone(stored)
        self.assertEqual(stored.status, IncidentStatus.PATCH_PROPOSED)
        self.assertEqual(stored.patch_id, incident.patch_id)
        self.assertEqual(stored.patch_branch, incident.patch_branch)

    def test_complete_infrastructure_healing_cycle(self):
        # Infrastructure failure test
        health_fail = HealthCheckResult(
            is_healthy=False,
            status_code=503,
            failure_reason="Simulated failure",
            detection_source="http_probe",
            is_code_error=False,
        )

        self.mock_client.post.return_value.status_code = 200
        self.mock_client.post.return_value.json.return_value = {
            "status": "restarted",
            "message": "Container restarted",
        }
        self.mock_client.get.return_value.status_code = 200
        self.mock_client.get.return_value.json.return_value = {
            "status": "healthy",
            "data": {"result": [{"value": [1234, "1"]}]},
        }

        incident = self.manager.handle_failure(health_fail)
        self.assertEqual(incident.status, IncidentStatus.RESOLVED)
        self.assertEqual(incident.recovery_action, RecoveryAction.RESTART_CONTAINER)
        self.assertEqual(incident.recovery_attempts, 1)


if __name__ == "__main__":
    unittest.main()
