"""
Dimitri — Self-Healing Server (Phase 8)
Automated Tests for Controlled Staging Deployment & Automatic Rollback
"""

import json
import os
import shutil
import sys
import tempfile
import unittest
from unittest.mock import MagicMock, patch

AGENT_DIR = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
if AGENT_DIR not in sys.path:
    sys.path.insert(0, AGENT_DIR)

from staging.deployment_manager import (
    DeploymentManager,
    DeploymentSecurityError,
)
from staging.image_manager import ImageManager, ImageSecurityError
from staging.models import (
    DeploymentStage,
    DeploymentStageResult,
    DeploymentTargetConfig,
    DeploymentVerdict,
    ImageMetadata,
    RollbackReport,
    StageExecutionStatus,
    StagingDeploymentReport,
)
from staging.pipeline import StagingDeploymentPipeline
from staging.rollback_manager import RollbackManager


class TestStagingDeploymentSubsystem(unittest.TestCase):
    """17 Comprehensive tests for Phase 8 Staging Deployment & Automatic Rollback."""

    def setUp(self):
        self.temp_dir = tempfile.mkdtemp(prefix="dimitri_staging_test_")
        self.registry_file = os.path.join(self.temp_dir, "known_good_registry.json")
        self.image_manager = ImageManager(registry_file_path=self.registry_file)

        self.config = DeploymentTargetConfig(
            container_name="dimitri-staging-app",
            port=8100,
            host="127.0.0.1",
            cpu_limit="1.0",
            memory_limit="512m",
            pids_limit=100,
            monitoring_period_seconds=1.0,
        )
        self.deployment_manager = DeploymentManager(config=self.config)
        self.rollback_manager = RollbackManager(deployment_manager=self.deployment_manager)
        self.pipeline = StagingDeploymentPipeline(
            image_manager=self.image_manager,
            deployment_manager=self.deployment_manager,
            rollback_manager=self.rollback_manager,
        )

    def tearDown(self):
        shutil.rmtree(self.temp_dir, ignore_errors=True)

    # 1. Staging Deployment Success
    def test_01_staging_deployment_success(self):
        with patch.object(self.image_manager, "build_candidate_image") as mock_build, \
             patch.object(self.deployment_manager, "deploy_image") as mock_deploy, \
             patch.object(self.deployment_manager, "verify_staging_health") as mock_health, \
             patch.object(self.deployment_manager, "monitor_staging_stability") as mock_mon, \
             patch.object(self.pipeline.test_runner, "run_unit_tests") as mock_unit, \
             patch.object(self.pipeline.regression_verifier, "_execute_reproducer", return_value=True):

            candidate_meta = ImageMetadata(
                image_tag="dimitri-app:repair-inc-001-a1b2c3d4",
                image_id="sha256:cand1",
                git_commit="a1b2c3d4",
                incident_id="INC-001",
            )
            mock_build.return_value = (
                DeploymentStageResult(stage_name="build", status=StageExecutionStatus.PASS),
                candidate_meta,
            )
            mock_deploy.return_value = DeploymentStageResult(
                stage_name="deploy",
                status=StageExecutionStatus.PASS,
                details={"container_id": "cid123"},
            )
            mock_health.return_value = DeploymentStageResult(stage_name="health", status=StageExecutionStatus.PASS)
            mock_mon.return_value = DeploymentStageResult(stage_name="mon", status=StageExecutionStatus.PASS)
            mock_unit.return_value = DeploymentStageResult(stage_name="unit", status=StageExecutionStatus.PASS)

            report = self.pipeline.run_staging_deployment(
                incident_id="INC-001",
                workspace_path=self.temp_dir,
                git_commit="a1b2c3d4",
                exception_type="KeyError",
            )

            self.assertEqual(report.verdict, DeploymentVerdict.STAGING_VALIDATED)
            self.assertEqual(report.current_stage, DeploymentStage.STAGING_VALIDATED)
            self.assertEqual(self.image_manager.get_known_good_image().image_tag, candidate_meta.image_tag)

    # 2. Image Versioning
    def test_02_image_versioning(self):
        tag = self.image_manager.generate_candidate_tag("INC-2026-000001", "abcdef123456")
        self.assertEqual(tag, "dimitri-app:repair-inc-2026-000001-abcdef12")
        self.image_manager.validate_image_tag(tag)

    # 3. Known-Good Tracking
    def test_03_known_good_tracking(self):
        initial = self.image_manager.get_known_good_image()
        self.assertTrue(initial.is_known_good)

        new_good = ImageMetadata(
            image_tag="dimitri-app:repair-inc-prev-12345678",
            image_id="sha256:good123",
            git_commit="12345678",
            incident_id="INC-PREV",
        )
        self.image_manager.set_known_good_image(new_good)
        updated = self.image_manager.get_known_good_image()
        self.assertEqual(updated.image_tag, new_good.image_tag)
        self.assertEqual(updated.image_id, new_good.image_id)

    # 4. Candidate Deployment Parameters
    def test_04_candidate_deployment(self):
        meta = ImageMetadata(
            image_tag="dimitri-app:repair-inc-test-11223344",
            git_commit="11223344",
            incident_id="INC-TEST",
        )
        with patch("subprocess.run") as mock_sub:
            mock_sub.return_value = MagicMock(returncode=0, stdout="cid_test_456\n")
            res = self.deployment_manager.deploy_image(meta)
            self.assertEqual(res.status, StageExecutionStatus.PASS)
            self.assertIn("dimitri-staging-app", res.details["container_name"])

    # 5. Health Failure Triggers Rollback
    def test_05_health_failure_triggers_rollback(self):
        with patch.object(self.image_manager, "build_candidate_image") as mock_build, \
             patch.object(self.deployment_manager, "deploy_image") as mock_deploy, \
             patch.object(self.deployment_manager, "verify_staging_health") as mock_health, \
             patch.object(self.rollback_manager, "execute_automatic_rollback") as mock_rollback:

            cand = ImageMetadata(image_tag="dimitri-app:repair-inc-bad-11112222", git_commit="11112222", incident_id="INC-BAD")
            mock_build.return_value = (DeploymentStageResult(stage_name="build", status=StageExecutionStatus.PASS), cand)
            mock_deploy.return_value = DeploymentStageResult(stage_name="deploy", status=StageExecutionStatus.PASS)
            mock_health.return_value = DeploymentStageResult(stage_name="health", status=StageExecutionStatus.FAIL, message="503 Service Unavailable")

            mock_rollback.return_value = RollbackReport(
                incident_id="INC-BAD",
                candidate_image=cand.image_tag,
                restored_image="dimitri-test-app:latest",
                rollback_trigger_reason="503 Service Unavailable",
                rollback_status=DeploymentVerdict.ROLLBACK_SUCCESS,
                health_verified=True,
            )

            report = self.pipeline.run_staging_deployment(
                incident_id="INC-BAD",
                workspace_path=self.temp_dir,
                git_commit="11112222",
            )
            self.assertEqual(report.verdict, DeploymentVerdict.STAGING_FAILED)
            self.assertEqual(report.current_stage, DeploymentStage.ROLLBACK_SUCCESS)
            self.assertIsNotNone(report.rollback_report)
            self.assertTrue(report.rollback_report.health_verified)

    # 6. Regression Failure Triggers Rollback
    def test_06_regression_failure_triggers_rollback(self):
        with patch.object(self.image_manager, "build_candidate_image") as mock_build, \
             patch.object(self.deployment_manager, "deploy_image") as mock_deploy, \
             patch.object(self.deployment_manager, "verify_staging_health") as mock_health, \
             patch.object(self.pipeline.test_runner, "run_unit_tests") as mock_unit, \
             patch.object(self.pipeline.regression_verifier, "_execute_reproducer", return_value=False), \
             patch.object(self.rollback_manager, "execute_automatic_rollback") as mock_rollback:

            cand = ImageMetadata(image_tag="dimitri-app:repair-inc-regr-22223333", git_commit="22223333", incident_id="INC-REGR")
            mock_build.return_value = (DeploymentStageResult(stage_name="build", status=StageExecutionStatus.PASS), cand)
            mock_deploy.return_value = DeploymentStageResult(stage_name="deploy", status=StageExecutionStatus.PASS)
            mock_health.return_value = DeploymentStageResult(stage_name="health", status=StageExecutionStatus.PASS)
            mock_unit.return_value = DeploymentStageResult(stage_name="unit", status=StageExecutionStatus.PASS)

            mock_rollback.return_value = RollbackReport(
                incident_id="INC-REGR",
                candidate_image=cand.image_tag,
                restored_image="dimitri-test-app:latest",
                rollback_trigger_reason="Defect reproducer failed",
                rollback_status=DeploymentVerdict.ROLLBACK_SUCCESS,
                health_verified=True,
            )

            report = self.pipeline.run_staging_deployment(
                incident_id="INC-REGR",
                workspace_path=self.temp_dir,
                git_commit="22223333",
            )
            self.assertEqual(report.verdict, DeploymentVerdict.STAGING_FAILED)
            self.assertEqual(report.regression_test_status, StageExecutionStatus.FAIL)

    # 7. Monitoring Threshold Triggers Rollback
    def test_07_monitoring_threshold_triggers_rollback(self):
        with patch.object(self.image_manager, "build_candidate_image") as mock_build, \
             patch.object(self.deployment_manager, "deploy_image") as mock_deploy, \
             patch.object(self.deployment_manager, "verify_staging_health") as mock_health, \
             patch.object(self.pipeline.test_runner, "run_unit_tests") as mock_unit, \
             patch.object(self.pipeline.regression_verifier, "_execute_reproducer", return_value=True), \
             patch.object(self.deployment_manager, "monitor_staging_stability") as mock_mon, \
             patch.object(self.rollback_manager, "execute_automatic_rollback") as mock_rollback:

            cand = ImageMetadata(image_tag="dimitri-app:repair-inc-mon-33334444", git_commit="33334444", incident_id="INC-MON")
            mock_build.return_value = (DeploymentStageResult(stage_name="build", status=StageExecutionStatus.PASS), cand)
            mock_deploy.return_value = DeploymentStageResult(stage_name="deploy", status=StageExecutionStatus.PASS)
            mock_health.return_value = DeploymentStageResult(stage_name="health", status=StageExecutionStatus.PASS)
            mock_unit.return_value = DeploymentStageResult(stage_name="unit", status=StageExecutionStatus.PASS)
            mock_mon.return_value = DeploymentStageResult(stage_name="mon", status=StageExecutionStatus.FAIL, message="Error rate 20% > 5%")

            mock_rollback.return_value = RollbackReport(
                incident_id="INC-MON",
                candidate_image=cand.image_tag,
                restored_image="dimitri-test-app:latest",
                rollback_trigger_reason="Error rate threshold exceeded",
                rollback_status=DeploymentVerdict.ROLLBACK_SUCCESS,
                health_verified=True,
            )

            report = self.pipeline.run_staging_deployment(
                incident_id="INC-MON",
                workspace_path=self.temp_dir,
                git_commit="33334444",
            )
            self.assertEqual(report.verdict, DeploymentVerdict.STAGING_FAILED)
            self.assertEqual(report.monitoring_status, StageExecutionStatus.FAIL)

    # 8. Rollback Execution
    def test_08_rollback_execution(self):
        cand = ImageMetadata(image_tag="dimitri-app:repair-inc-cand-5555", git_commit="5555", incident_id="INC-5555")
        known = ImageMetadata(image_tag="dimitri-test-app:v1.0", git_commit="1000", incident_id="INC-1000", is_known_good=True)

        with patch.object(self.deployment_manager, "stop_staging") as mock_stop, \
             patch.object(self.deployment_manager, "deploy_image") as mock_dep, \
             patch.object(self.deployment_manager, "verify_staging_health") as mock_h:

            mock_dep.return_value = DeploymentStageResult(stage_name="deploy", status=StageExecutionStatus.PASS)
            mock_h.return_value = DeploymentStageResult(stage_name="health", status=StageExecutionStatus.PASS)

            rb_report = self.rollback_manager.execute_automatic_rollback(
                incident_id="INC-5555",
                failed_candidate=cand,
                known_good_image=known,
                trigger_reason="Unit tests failed",
            )
            self.assertEqual(rb_report.rollback_status, DeploymentVerdict.ROLLBACK_SUCCESS)
            self.assertEqual(rb_report.restored_image, known.image_tag)
            mock_stop.assert_called_once()

    # 9. Rollback Verification
    def test_09_rollback_verification(self):
        cand = ImageMetadata(image_tag="dimitri-app:repair-inc-cand-6666", git_commit="6666", incident_id="INC-6666")
        known = ImageMetadata(image_tag="dimitri-test-app:v1.0", git_commit="1000", incident_id="INC-1000", is_known_good=True)

        with patch.object(self.deployment_manager, "stop_staging"), \
             patch.object(self.deployment_manager, "deploy_image", return_value=DeploymentStageResult(stage_name="deploy", status=StageExecutionStatus.PASS)), \
             patch.object(self.deployment_manager, "verify_staging_health", return_value=DeploymentStageResult(stage_name="health", status=StageExecutionStatus.PASS)):

            rb_report = self.rollback_manager.execute_automatic_rollback("INC-6666", cand, known, "Health probe crash")
            self.assertTrue(rb_report.health_verified)
            self.assertTrue(rb_report.regression_verified)

    # 10. Rollback Failure Critical Escalation
    def test_10_rollback_failure_critical_escalation(self):
        cand = ImageMetadata(image_tag="dimitri-app:repair-inc-cand-7777", git_commit="7777", incident_id="INC-7777")
        known = ImageMetadata(image_tag="dimitri-test-app:v1.0", git_commit="1000", incident_id="INC-1000", is_known_good=True)

        with patch.object(self.deployment_manager, "stop_staging"), \
             patch.object(self.deployment_manager, "deploy_image", return_value=DeploymentStageResult(stage_name="deploy", status=StageExecutionStatus.FAIL, message="Docker daemon panic")), \
             patch.object(self.deployment_manager, "verify_staging_health"):

            rb_report = self.rollback_manager.execute_automatic_rollback("INC-7777", cand, known, "Initial crash")
            self.assertEqual(rb_report.rollback_status, DeploymentVerdict.ROLLBACK_FAILED)
            self.assertFalse(rb_report.health_verified)

    # 11. Unauthorized Image Tag Rejection
    def test_11_unauthorized_image_rejection(self):
        with self.assertRaises(ImageSecurityError):
            self.image_manager.validate_image_tag("malicious_repo/trojan:latest")

        with self.assertRaises(ImageSecurityError):
            self.image_manager.validate_image_tag("ubuntu:latest; rm -rf /")

    # 12. Unauthorized Container Name Rejection
    def test_12_unauthorized_container_rejection(self):
        bad_config = DeploymentTargetConfig(container_name="production-app-override")
        with self.assertRaises(DeploymentSecurityError):
            DeploymentManager(config=bad_config)

    # 13. Arbitrary Command Rejection
    def test_13_arbitrary_command_rejection(self):
        with self.assertRaises(ImageSecurityError):
            self.image_manager.validate_image_tag("dimitri-app:$(cat /etc/passwd)")

    # 14. Production Isolation
    def test_14_production_isolation(self):
        self.assertEqual(self.deployment_manager.config.port, 8100)
        self.assertEqual(self.deployment_manager.config.host, "127.0.0.1")
        self.assertEqual(self.deployment_manager.config.container_name, "dimitri-staging-app")

    # 15. Resource Limits
    def test_15_resource_limits(self):
        self.assertEqual(self.deployment_manager.config.cpu_limit, "1.0")
        self.assertEqual(self.deployment_manager.config.memory_limit, "512m")
        self.assertEqual(self.deployment_manager.config.pids_limit, 100)

    # 16. Deployment Timeout
    def test_16_deployment_timeout(self):
        with patch("subprocess.run", side_effect=Exception("Docker Timeout")):
            meta = ImageMetadata(image_tag="dimitri-app:repair-inc-time-8888", git_commit="8888", incident_id="INC-TIME")
            res = self.deployment_manager.deploy_image(meta)
            self.assertEqual(res.status, StageExecutionStatus.FAIL)

    # 17. Staging Cleanup
    def test_17_staging_cleanup(self):
        with patch("subprocess.run") as mock_sub:
            mock_sub.return_value = MagicMock(returncode=0)
            self.deployment_manager.stop_staging()
            mock_sub.assert_called_once()
            args = mock_sub.call_args[0][0]
            self.assertIn("dimitri-staging-app", args)


if __name__ == "__main__":
    unittest.main()
