"""
Dimitri — Self-Healing Server (Phase 10)
Comprehensive Production Deployment, Canary Rollout, Safety Gates & Rollback Test Suite
"""

import os
import shutil
import sys
import tempfile
import time
import unittest
from unittest.mock import MagicMock, patch

AGENT_DIR = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
if AGENT_DIR not in sys.path:
    sys.path.insert(0, AGENT_DIR)

from approvals.approval_manager import ApprovalManager
from approvals.models import ApprovalRecord, ApprovalStatus
from patching.models import CodePatchProposal
from policy.autonomy import AutonomyAction, AutonomyLevel, AutonomyPolicyEngine, PolicyDecisionStatus
from production.canary_manager import CanaryManager
from production.deployment_lock import DeploymentLock, DeploymentLockError
from production.models import (
    CanaryReport,
    PreDeploymentSnapshot,
    ProductionConfig,
    ProductionDeploymentReport,
    ProductionDeploymentStage,
    ProductionDeploymentVerdict,
    ProductionRollbackReport,
)
from production.pipeline import ProductionDeploymentPipeline
from production.production_deployer import ProductionDeployer
from production.production_rollback_manager import ProductionRollbackManager
from storage import SQLiteIncidentStorage


class TestProductionDeploymentSubsystem(unittest.TestCase):
    def setUp(self):
        self.temp_dir = tempfile.mkdtemp()
        self.db_path = os.path.join(self.temp_dir, "test_prod.db")
        self.storage = SQLiteIncidentStorage(self.db_path)
        self.config = ProductionConfig(
            canary_monitoring_period_seconds=0.1,
            production_monitoring_period_seconds=0.1,
        )
        self.approval_mgr = ApprovalManager(secret_key="test-prod-secret")

        # Mock deployer & canary by default to prevent docker daemon requirements in unit tests
        self.mock_deployer = MagicMock(spec=ProductionDeployer)
        self.mock_canary = MagicMock(spec=CanaryManager)
        self.mock_rollback = MagicMock(spec=ProductionRollbackManager)
        self.lock = DeploymentLock()

        self.pipeline = ProductionDeploymentPipeline(
            canary_manager=self.mock_canary,
            production_deployer=self.mock_deployer,
            rollback_manager=self.mock_rollback,
            deployment_lock=self.lock,
            config=self.config,
        )

        # Standard baseline setup
        self.incident_id = "INC-PROD-001"
        self.repair_commit = "94160adc"
        self.candidate_digest = "dimitri-app:repair-inc-prod-001-94160adc"
        self.known_good_digest = "dimitri-test-app:v1.0"

        # Create pre-approved record
        self.approval = self.approval_mgr.request_approval(
            incident_id=self.incident_id,
            requested_action="DEPLOY_PRODUCTION",
            required_level=5,
            current_level=5,
            metadata={"image_digest": self.candidate_digest, "repair_commit": self.repair_commit},
        )
        self.approval_mgr.grant_approval(
            approval_id=self.approval.approval_id,
            approval_token=self.approval.approval_token,
            approver="admin@internal",
        )

        # Setup standard mock returns
        self.mock_snapshot = PreDeploymentSnapshot(
            snapshot_id="SNAP-TEST-001",
            incident_id=self.incident_id,
            approval_id=self.approval.approval_id,
            container_id="initial-prod-container-id",
            container_name="dimitri-test-app",
            image_tag=self.known_good_digest,
            image_digest=self.known_good_digest,
            git_commit="initial-git-commit",
        )
        self.mock_deployer.capture_pre_deployment_snapshot.return_value = self.mock_snapshot
        self.mock_deployer.replace_production_container.return_value = (True, "new-prod-container-id", [])
        self.mock_deployer.monitor_production_stability.return_value = (True, [])

        self.mock_canary.run_canary_validation.return_value = CanaryReport(
            canary_container_id="canary-container-123",
            canary_container_name="dimitri-production-canary",
            canary_port=8101,
            image_digest=self.candidate_digest,
            health_check_status="PASS",
            verdict=ProductionDeploymentVerdict.CANARY_VALIDATED,
        )

    def tearDown(self):
        shutil.rmtree(self.temp_dir, ignore_errors=True)

    # 1. Policy Gate: Level < 5 Rejection
    def test_01_policy_gate_rejection_level_below_5(self):
        policy = AutonomyPolicyEngine(current_level=4, production_deployment_enabled=True)
        report = self.pipeline.run_production_deployment(
            incident_id=self.incident_id,
            approval_id=self.approval.approval_id,
            repair_commit=self.repair_commit,
            candidate_image_digest=self.candidate_digest,
            autonomy_policy=policy,
            approval_manager=self.approval_mgr,
            is_staging_validated=True,
        )
        self.assertEqual(report.verdict, ProductionDeploymentVerdict.REJECTED)
        self.assertIn("AUTONOMY_LEVEL_BELOW_PRODUCTION", report.failure_reasons)

    # 2. Policy Gate: Feature Flag Disabled Rejection
    def test_02_policy_gate_rejection_feature_flag_disabled(self):
        policy = AutonomyPolicyEngine(current_level=5, production_deployment_enabled=False)
        report = self.pipeline.run_production_deployment(
            incident_id=self.incident_id,
            approval_id=self.approval.approval_id,
            repair_commit=self.repair_commit,
            candidate_image_digest=self.candidate_digest,
            autonomy_policy=policy,
            approval_manager=self.approval_mgr,
            is_staging_validated=True,
        )
        self.assertEqual(report.verdict, ProductionDeploymentVerdict.REJECTED)
        self.assertIn("PRODUCTION_DEPLOYMENT_NOT_ALLOWED", report.failure_reasons)

    # 3. Staging Prerequisite Rejection
    def test_03_staging_not_validated_rejection(self):
        policy = AutonomyPolicyEngine(current_level=5, production_deployment_enabled=True)
        report = self.pipeline.run_production_deployment(
            incident_id=self.incident_id,
            approval_id=self.approval.approval_id,
            repair_commit=self.repair_commit,
            candidate_image_digest=self.candidate_digest,
            autonomy_policy=policy,
            approval_manager=self.approval_mgr,
            is_staging_validated=False,
        )
        self.assertEqual(report.verdict, ProductionDeploymentVerdict.REJECTED)
        self.assertIn("STAGING_NOT_VALIDATED", report.failure_reasons)

    # 4. Database Migration Rejection
    def test_04_database_migration_rejection(self):
        policy = AutonomyPolicyEngine(current_level=5, production_deployment_enabled=True)
        bad_patch = CodePatchProposal(
            incident_id=self.incident_id,
            patch_id="PATCH-DB-MIG",
            target_file="app/migrations/001_initial.sql",
            original_content="-- initial",
            patched_content="-- initial\nALTER TABLE users ADD COLUMN is_admin BOOLEAN;",
            unified_diff="--- a/app/migrations/001_initial.sql\n+++ b/app/migrations/001_initial.sql\n@@ -1 +1 @@\n+ALTER TABLE users ADD COLUMN is_admin BOOLEAN;",
            explanation="Add admin column",
            description="Add admin column",
        )
        report = self.pipeline.run_production_deployment(
            incident_id=self.incident_id,
            approval_id=self.approval.approval_id,
            repair_commit=self.repair_commit,
            candidate_image_digest=self.candidate_digest,
            autonomy_policy=policy,
            approval_manager=self.approval_mgr,
            is_staging_validated=True,
            patch=bad_patch,
        )
        self.assertEqual(report.verdict, ProductionDeploymentVerdict.REJECTED)
        self.assertIn("DATABASE_CHANGE_REQUIRES_MANUAL_REVIEW", report.failure_reasons)

    # 5. Configuration & Secret Change Rejection
    def test_05_configuration_change_rejection(self):
        policy = AutonomyPolicyEngine(current_level=5, production_deployment_enabled=True)
        bad_patch = CodePatchProposal(
            incident_id=self.incident_id,
            patch_id="PATCH-ENV",
            target_file="app/.env",
            original_content="DB_PASSWORD=secret",
            patched_content="DB_PASSWORD=hacked",
            unified_diff="--- a/app/.env\n+++ b/app/.env\n@@ -1 +1 @@\n+DB_PASSWORD=hacked",
            explanation="Modify env",
            description="Modify env",
        )
        report = self.pipeline.run_production_deployment(
            incident_id=self.incident_id,
            approval_id=self.approval.approval_id,
            repair_commit=self.repair_commit,
            candidate_image_digest=self.candidate_digest,
            autonomy_policy=policy,
            approval_manager=self.approval_mgr,
            is_staging_validated=True,
            patch=bad_patch,
        )
        self.assertEqual(report.verdict, ProductionDeploymentVerdict.REJECTED)
        self.assertIn("CONFIGURATION_CHANGE_REQUIRES_MANUAL_REVIEW", report.failure_reasons)

    # 6. Missing or Expired Approval Rejection
    def test_06_missing_or_expired_approval_rejection(self):
        policy = AutonomyPolicyEngine(current_level=5, production_deployment_enabled=True)
        # Expired approval
        exp_req = self.approval_mgr.request_approval(
            incident_id=self.incident_id,
            requested_action="DEPLOY_PRODUCTION",
            required_level=5,
            current_level=5,
            timeout_seconds=0.01,
        )
        time.sleep(0.05)
        report = self.pipeline.run_production_deployment(
            incident_id=self.incident_id,
            approval_id=exp_req.approval_id,
            repair_commit=self.repair_commit,
            candidate_image_digest=self.candidate_digest,
            autonomy_policy=policy,
            approval_manager=self.approval_mgr,
            is_staging_validated=True,
        )
        self.assertEqual(report.verdict, ProductionDeploymentVerdict.REJECTED)
        self.assertTrue(any("EXPIRED" in r for r in report.failure_reasons))

    # 7. Approval Incident Mismatch Rejection
    def test_07_approval_incident_mismatch_rejection(self):
        policy = AutonomyPolicyEngine(current_level=5, production_deployment_enabled=True)
        report = self.pipeline.run_production_deployment(
            incident_id="INC-DIFFERENT-999",
            approval_id=self.approval.approval_id,
            repair_commit=self.repair_commit,
            candidate_image_digest=self.candidate_digest,
            autonomy_policy=policy,
            approval_manager=self.approval_mgr,
            is_staging_validated=True,
        )
        self.assertEqual(report.verdict, ProductionDeploymentVerdict.REJECTED)
        self.assertIn("APPROVAL_INCIDENT_MISMATCH", report.failure_reasons)

    # 8. Approval Image Digest Mismatch Rejection
    def test_08_approval_digest_mismatch_rejection(self):
        policy = AutonomyPolicyEngine(current_level=5, production_deployment_enabled=True)
        report = self.pipeline.run_production_deployment(
            incident_id=self.incident_id,
            approval_id=self.approval.approval_id,
            repair_commit=self.repair_commit,
            candidate_image_digest="dimitri-app:different-tampered-image-digest",
            autonomy_policy=policy,
            approval_manager=self.approval_mgr,
            is_staging_validated=True,
        )
        self.assertEqual(report.verdict, ProductionDeploymentVerdict.REJECTED)
        self.assertTrue(any("IMAGE_DIGEST_MISMATCH" in r for r in report.failure_reasons))

    # 9. Deployment Lock Mutual Exclusion
    def test_09_deployment_lock_mutual_exclusion(self):
        self.lock.acquire("ACTIVE-DEPLOY-001")
        policy = AutonomyPolicyEngine(current_level=5, production_deployment_enabled=True)
        report = self.pipeline.run_production_deployment(
            incident_id=self.incident_id,
            approval_id=self.approval.approval_id,
            repair_commit=self.repair_commit,
            candidate_image_digest=self.candidate_digest,
            autonomy_policy=policy,
            approval_manager=self.approval_mgr,
            is_staging_validated=True,
        )
        self.assertEqual(report.verdict, ProductionDeploymentVerdict.REJECTED)
        self.assertIn("DEPLOYMENT_ALREADY_IN_PROGRESS", report.failure_reasons)
        self.lock.release("ACTIVE-DEPLOY-001")

    # 10. Idempotent Repeated Deployment
    def test_10_idempotent_deployment(self):
        policy = AutonomyPolicyEngine(current_level=5, production_deployment_enabled=True)
        report1 = self.pipeline.run_production_deployment(
            incident_id=self.incident_id,
            approval_id=self.approval.approval_id,
            repair_commit=self.repair_commit,
            candidate_image_digest=self.candidate_digest,
            autonomy_policy=policy,
            approval_manager=self.approval_mgr,
            is_staging_validated=True,
        )
        self.assertEqual(report1.verdict, ProductionDeploymentVerdict.PRODUCTION_VALIDATED)

        # Repeated request returns existing record
        report2 = self.pipeline.run_production_deployment(
            incident_id=self.incident_id,
            approval_id=self.approval.approval_id,
            repair_commit=self.repair_commit,
            candidate_image_digest=self.candidate_digest,
            autonomy_policy=policy,
            approval_manager=self.approval_mgr,
            is_staging_validated=True,
        )
        self.assertEqual(report1.deployment_id, report2.deployment_id)

    # 11. Pre-Deployment Snapshot Capture
    def test_11_pre_deployment_snapshot(self):
        policy = AutonomyPolicyEngine(current_level=5, production_deployment_enabled=True)
        report = self.pipeline.run_production_deployment(
            incident_id=self.incident_id,
            approval_id=self.approval.approval_id,
            repair_commit=self.repair_commit,
            candidate_image_digest=self.candidate_digest,
            autonomy_policy=policy,
            approval_manager=self.approval_mgr,
            is_staging_validated=True,
        )
        self.assertIsNotNone(report.pre_snapshot)
        self.assertEqual(report.pre_snapshot.image_tag, self.known_good_digest)
        self.assertEqual(report.pre_snapshot.container_name, "dimitri-test-app")

    # 12. Canary Validation Success
    def test_12_canary_deployment_success(self):
        policy = AutonomyPolicyEngine(current_level=5, production_deployment_enabled=True)
        report = self.pipeline.run_production_deployment(
            incident_id=self.incident_id,
            approval_id=self.approval.approval_id,
            repair_commit=self.repair_commit,
            candidate_image_digest=self.candidate_digest,
            autonomy_policy=policy,
            approval_manager=self.approval_mgr,
            is_staging_validated=True,
        )
        self.assertEqual(report.canary_report.verdict, ProductionDeploymentVerdict.CANARY_VALIDATED)
        self.assertEqual(report.canary_report.health_check_status, "PASS")

    # 13. Canary Failure Aborts Rollout
    def test_13_canary_health_failure_aborts(self):
        policy = AutonomyPolicyEngine(current_level=5, production_deployment_enabled=True)
        self.mock_canary.run_canary_validation.return_value = CanaryReport(
            canary_container_id="canary-bad-1",
            canary_container_name="dimitri-production-canary",
            canary_port=8101,
            image_digest=self.candidate_digest,
            health_check_status="FAILED",
            verdict=ProductionDeploymentVerdict.CANARY_FAILED,
            failure_reasons=["503 Service Unavailable"],
        )
        report = self.pipeline.run_production_deployment(
            incident_id=self.incident_id,
            approval_id=self.approval.approval_id,
            repair_commit=self.repair_commit,
            candidate_image_digest=self.candidate_digest,
            autonomy_policy=policy,
            approval_manager=self.approval_mgr,
            is_staging_validated=True,
        )
        self.assertEqual(report.verdict, ProductionDeploymentVerdict.CANARY_FAILED)
        self.mock_deployer.replace_production_container.assert_not_called()

    # 14. Production Rollout Success
    def test_14_production_rollout_success(self):
        policy = AutonomyPolicyEngine(current_level=5, production_deployment_enabled=True)
        report = self.pipeline.run_production_deployment(
            incident_id=self.incident_id,
            approval_id=self.approval.approval_id,
            repair_commit=self.repair_commit,
            candidate_image_digest=self.candidate_digest,
            autonomy_policy=policy,
            approval_manager=self.approval_mgr,
            is_staging_validated=True,
        )
        self.assertEqual(report.verdict, ProductionDeploymentVerdict.PRODUCTION_VALIDATED)
        self.assertEqual(report.current_stage, ProductionDeploymentStage.PRODUCTION_VALIDATED)
        self.assertEqual(report.post_monitoring_status, "PASS")

    # 15. Production Rollout Failure Triggers Automatic Rollback
    def test_15_production_rollout_failure_triggers_rollback(self):
        policy = AutonomyPolicyEngine(current_level=5, production_deployment_enabled=True)
        self.mock_deployer.replace_production_container.return_value = (False, None, ["Container start error"])
        self.mock_rollback.execute_production_rollback.return_value = ProductionRollbackReport(
            rollback_id="PROD-RB-001",
            incident_id=self.incident_id,
            failed_image_digest=self.candidate_digest,
            restored_image_digest=self.known_good_digest,
            rollback_status=ProductionDeploymentVerdict.ROLLBACK_SUCCESS,
            rollback_trigger_reason="Rollout failed",
            health_verified=True,
            duration_seconds=1.2,
        )
        report = self.pipeline.run_production_deployment(
            incident_id=self.incident_id,
            approval_id=self.approval.approval_id,
            repair_commit=self.repair_commit,
            candidate_image_digest=self.candidate_digest,
            autonomy_policy=policy,
            approval_manager=self.approval_mgr,
            is_staging_validated=True,
        )
        self.assertEqual(report.verdict, ProductionDeploymentVerdict.ROLLBACK_SUCCESS)
        self.assertIsNotNone(report.rollback_report)
        self.assertTrue(report.rollback_report.health_verified)

    # 16. Post-Deployment Monitoring Failure Triggers Rollback
    def test_16_post_deployment_monitoring_failure_triggers_rollback(self):
        policy = AutonomyPolicyEngine(current_level=5, production_deployment_enabled=True)
        self.mock_deployer.monitor_production_stability.return_value = (False, ["5xx error spike 25%"])
        self.mock_rollback.execute_production_rollback.return_value = ProductionRollbackReport(
            rollback_id="PROD-RB-002",
            incident_id=self.incident_id,
            failed_image_digest=self.candidate_digest,
            restored_image_digest=self.known_good_digest,
            rollback_status=ProductionDeploymentVerdict.ROLLBACK_SUCCESS,
            rollback_trigger_reason="Post-deployment failure",
            health_verified=True,
            duration_seconds=1.5,
        )
        report = self.pipeline.run_production_deployment(
            incident_id=self.incident_id,
            approval_id=self.approval.approval_id,
            repair_commit=self.repair_commit,
            candidate_image_digest=self.candidate_digest,
            autonomy_policy=policy,
            approval_manager=self.approval_mgr,
            is_staging_validated=True,
        )
        self.assertEqual(report.verdict, ProductionDeploymentVerdict.ROLLBACK_SUCCESS)
        self.assertIsNotNone(report.rollback_report)

    # 17. Rollback Failure Critical Escalation
    def test_17_rollback_failure_critical_escalation(self):
        policy = AutonomyPolicyEngine(current_level=5, production_deployment_enabled=True)
        self.mock_deployer.replace_production_container.return_value = (False, None, ["Docker error"])
        self.mock_rollback.execute_production_rollback.return_value = ProductionRollbackReport(
            rollback_id="PROD-RB-003",
            incident_id=self.incident_id,
            failed_image_digest=self.candidate_digest,
            restored_image_digest=self.known_good_digest,
            rollback_status=ProductionDeploymentVerdict.CRITICAL_ESCALATION,
            rollback_trigger_reason="Docker daemon crashed",
            health_verified=False,
            duration_seconds=2.0,
        )
        report = self.pipeline.run_production_deployment(
            incident_id=self.incident_id,
            approval_id=self.approval.approval_id,
            repair_commit=self.repair_commit,
            candidate_image_digest=self.candidate_digest,
            autonomy_policy=policy,
            approval_manager=self.approval_mgr,
            is_staging_validated=True,
        )
        self.assertEqual(report.verdict, ProductionDeploymentVerdict.CRITICAL_ESCALATION)
        self.assertFalse(report.rollback_report.health_verified)

    # 18. SQLite Persistence for Production Deployments
    def test_18_sqlite_persistence(self):
        policy = AutonomyPolicyEngine(current_level=5, production_deployment_enabled=True)
        report = self.pipeline.run_production_deployment(
            incident_id=self.incident_id,
            approval_id=self.approval.approval_id,
            repair_commit=self.repair_commit,
            candidate_image_digest=self.candidate_digest,
            autonomy_policy=policy,
            approval_manager=self.approval_mgr,
            is_staging_validated=True,
        )
        self.storage.save_production_deployment(report)
        stored = self.storage.get_production_deployment(report.deployment_id)
        self.assertIsNotNone(stored)
        self.assertEqual(stored["deployment_id"], report.deployment_id)
        self.assertEqual(stored["verdict"], "PRODUCTION_VALIDATED")
        self.assertEqual(stored["candidate_image_digest"], self.candidate_digest)


if __name__ == "__main__":
    unittest.main()
