"""
Integration unit tests for Dimitri IncidentManager Workflow (Phase 7).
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
from validation.pipeline import PatchValidationPipeline
from verifier import RecoveryVerifier


class TestIncidentManagerWorkflow(unittest.TestCase):
    def setUp(self):
        self.temp_dir = tempfile.TemporaryDirectory()
        self.db_path = os.path.join(self.temp_dir.name, "workflow_incidents.db")
        self.app_dir = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "..", "app"))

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
        self.val_pipeline = PatchValidationPipeline(
            enable_docker_sandbox=False,  # Subprocess unit tests only in unit test suite
        )
        self.manager = IncidentManager(
            agent_config=self.config,
            storage=self.storage,
            policy_engine=self.policy_engine,
            remediation_engine=self.remediation,
            verifier=self.verifier,
            diagnosis_engine=self.diagnosis_engine,
            patch_engine=self.patch_engine,
            validation_pipeline=self.val_pipeline,
        )

    def tearDown(self):
        self.temp_dir.cleanup()

    def test_complete_code_error_diagnostic_patching_and_sandbox_workflow(self):
        # Simulate code exception detected
        sample_tb = (
            f'Traceback (most recent call last):\n'
            f'  File "{os.path.join(self.app_dir, "main.py")}", line 153, in execute_simulated_key_error\n'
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

        # In Phase 9, code error incident passes sandbox (PATCH_ACCEPTED) and enters WAITING_FOR_APPROVAL (Level 2 autonomy)
        self.assertEqual(incident.failure_type, FailureType.APPLICATION_CODE_ERROR)
        self.assertIn(
            incident.status,
            [
                IncidentStatus.PATCH_ACCEPTED,
                IncidentStatus.WAITING_FOR_APPROVAL,
                IncidentStatus.STAGING_VALIDATED,
                IncidentStatus.ROLLED_BACK,
            ],
        )
        self.assertEqual(incident.exception_type, "KeyError")
        self.assertEqual(incident.source_file, "main.py")
        self.assertEqual(incident.confidence_category, "HIGH")
        self.assertIsNotNone(incident.patch_id)
        self.assertIsNotNone(incident.patch_branch)
        self.assertTrue(incident.patch_branch.startswith("fix/incident-"))
        self.assertIsNotNone(incident.sandbox_validation_report)
        self.assertEqual(incident.sandbox_validation_report.get("result"), "PATCH_ACCEPTED")
        self.assertEqual(incident.recovery_attempts, 0)  # No container restarts executed!

        # Check audit trail has all lifecycle stages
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
        self.assertIn("patch_testing_started", event_types)
        self.assertIn("patch_sandbox_validation_passed", event_types)

        # Verify stored in SQLite
        stored = self.manager.storage.get_incident(incident.incident_id)
        self.assertIsNotNone(stored)
        self.assertIn(
            stored.status,
            [
                IncidentStatus.PATCH_ACCEPTED,
                IncidentStatus.WAITING_FOR_APPROVAL,
                IncidentStatus.STAGING_VALIDATED,
                IncidentStatus.ROLLED_BACK,
            ],
        )
        self.assertEqual(stored.patch_id, incident.patch_id)
        self.assertIsNotNone(stored.sandbox_validation_report)

    def test_complete_infrastructure_healing_cycle(self):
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
