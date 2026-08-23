"""
Dimitri — Self-Healing Server (Phase 8)
Master Staging Deployment & Automatic Rollback Pipeline Orchestrator
"""

import logging
import os
import time
from typing import Optional
from patching.models import CodePatchProposal
from staging.deployment_manager import DeploymentManager
from staging.image_manager import ImageManager
from staging.models import (
    DeploymentStage,
    DeploymentStageResult,
    DeploymentVerdict,
    ImageMetadata,
    StageExecutionStatus,
    StagingDeploymentReport,
)
from staging.rollback_manager import RollbackManager
from validation.regression_verifier import BugFixRegressionVerifier
from validation.test_runner import TestRunner

logger = logging.getLogger("dimitri.staging.pipeline")


class StagingDeploymentPipeline:
    """Orchestrates candidate staging image builds, controlled deployments, health checks, and rollbacks."""

    def __init__(
        self,
        image_manager: Optional[ImageManager] = None,
        deployment_manager: Optional[DeploymentManager] = None,
        rollback_manager: Optional[RollbackManager] = None,
        test_runner: Optional[TestRunner] = None,
        regression_verifier: Optional[BugFixRegressionVerifier] = None,
    ) -> None:
        self.image_manager = image_manager or ImageManager()
        self.deployment_manager = deployment_manager or DeploymentManager()
        self.rollback_manager = rollback_manager or RollbackManager(self.deployment_manager)
        self.test_runner = test_runner or TestRunner()
        self.regression_verifier = regression_verifier or BugFixRegressionVerifier()

    def run_staging_deployment(
        self,
        incident_id: str,
        workspace_path: str,
        git_commit: str,
        patch: Optional[CodePatchProposal] = None,
        exception_type: str = "KeyError",
        skip_monitoring: bool = False,
    ) -> StagingDeploymentReport:
        """
        Execute full staging validation lifecycle:
        1. Record Known-Good Image Reference
        2. Build Immutable Candidate Docker Image
        3. Deploy Candidate to Staging (dimitri-staging-app on 127.0.0.1:8100)
        4. Staging /health and /metrics check
        5. Staging Unit, Integration, and Regression Tests
        6. Staging Stability Monitoring
        7. On Success -> STAGING_VALIDATED and update Known-Good
        8. On Failure -> Automatic Rollback to Known-Good
        """
        start_time = time.time()
        known_good = self.image_manager.get_known_good_image()
        logger.info(
            "STARTING STAGING DEPLOYMENT for incident %s (Known-Good: %s)",
            incident_id,
            known_good.image_tag,
        )

        dummy_candidate = ImageMetadata(
            image_tag=f"dimitri-app:repair-{incident_id.lower()}-{git_commit[:8]}",
            git_commit=git_commit,
            incident_id=incident_id,
        )

        report = StagingDeploymentReport(
            incident_id=incident_id,
            candidate_image=dummy_candidate,
            previous_known_good_image=known_good,
            verdict=DeploymentVerdict.STAGING_FAILED,
            current_stage=DeploymentStage.STAGING_DEPLOYMENT_REQUESTED,
            staging_port=self.deployment_manager.config.port,
            staging_container_name=self.deployment_manager.config.container_name,
        )

        try:
            # 1. Build Candidate Image
            report.current_stage = DeploymentStage.BUILDING
            build_res, candidate_meta = self.image_manager.build_candidate_image(
                workspace_path=workspace_path,
                incident_id=incident_id,
                git_commit=git_commit,
            )
            report.add_stage_result(build_res)

            if build_res.status != StageExecutionStatus.PASS or not candidate_meta:
                logger.error("Staging deployment failed at image build stage.")
                report.verdict = DeploymentVerdict.STAGING_FAILED
                report.duration_seconds = time.time() - start_time
                return report

            report.candidate_image = candidate_meta
            report.current_stage = DeploymentStage.BUILT

            # 2. Deploy Candidate to Staging Container
            report.current_stage = DeploymentStage.STAGING_DEPLOYING
            deploy_res = self.deployment_manager.deploy_image(candidate_meta)
            report.add_stage_result(deploy_res)
            report.staging_container_id = deploy_res.details.get("container_id")

            if deploy_res.status != StageExecutionStatus.PASS:
                return self._trigger_rollback(report, candidate_meta, known_good, deploy_res.message, start_time)

            # 3. Health & Metrics Validation
            report.current_stage = DeploymentStage.STAGING_HEALTH_CHECK
            health_res = self.deployment_manager.verify_staging_health(probes_required=3)
            report.health_check_status = health_res.status
            report.add_stage_result(health_res)

            if health_res.status != StageExecutionStatus.PASS:
                return self._trigger_rollback(report, candidate_meta, known_good, health_res.message, start_time)

            # 4. Regression & Test Suite Execution
            report.current_stage = DeploymentStage.STAGING_TESTING
            unit_res = self.test_runner.run_unit_tests(workspace_path)
            report.add_stage_result(unit_res)
            if unit_res.status != StageExecutionStatus.PASS:
                report.regression_test_status = StageExecutionStatus.FAIL
                return self._trigger_rollback(report, candidate_meta, known_good, unit_res.message, start_time)

            reproducer_code = self.regression_verifier._generate_reproducer_code(exception_type)
            regr_passed = self.regression_verifier._execute_reproducer(workspace_path, reproducer_code, timeout=15.0)
            regr_status = StageExecutionStatus.PASS if regr_passed else StageExecutionStatus.FAIL
            report.regression_test_status = regr_status
            regr_res = DeploymentStageResult(
                stage_name="staging_regression_test",
                status=regr_status,
                message="Defect reproducer verified in staging." if regr_passed else f"Defect reproducer failed in staging for {exception_type}.",
            )
            report.add_stage_result(regr_res)

            if not regr_passed:
                return self._trigger_rollback(report, candidate_meta, known_good, regr_res.message, start_time)

            # 5. Stability Monitoring Window
            if not skip_monitoring:
                report.current_stage = DeploymentStage.STAGING_MONITORING
                mon_res = self.deployment_manager.monitor_staging_stability(duration_seconds=5.0)
                report.monitoring_status = mon_res.status
                report.add_stage_result(mon_res)

                if mon_res.status != StageExecutionStatus.PASS:
                    return self._trigger_rollback(report, candidate_meta, known_good, mon_res.message, start_time)
            else:
                report.monitoring_status = StageExecutionStatus.SKIPPED

            # 6. All Stages Passed: Mark STAGING_VALIDATED & Promote to Known-Good
            report.current_stage = DeploymentStage.STAGING_VALIDATED
            report.verdict = DeploymentVerdict.STAGING_VALIDATED
            report.duration_seconds = time.time() - start_time
            self.image_manager.set_known_good_image(candidate_meta)
            logger.info("Incident %s: Staging Deployment SUCCESS -> Marked STAGING_VALIDATED", incident_id)
            return report

        except Exception as exc:
            logger.critical("Unexpected exception in staging pipeline: %s", exc)
            report.failure_reasons.append(str(exc))
            return self._trigger_rollback(report, dummy_candidate, known_good, str(exc), start_time)

    def _trigger_rollback(
        self,
        report: StagingDeploymentReport,
        candidate_meta: ImageMetadata,
        known_good: ImageMetadata,
        reason: str,
        start_time: float,
    ) -> StagingDeploymentReport:
        """Trigger autonomous rollback and record reports."""
        report.verdict = DeploymentVerdict.STAGING_FAILED
        report.current_stage = DeploymentStage.STAGING_FAILED
        logger.warning("Staging validation failed (%s); triggering automatic rollback...", reason)

        report.current_stage = DeploymentStage.ROLLING_BACK
        rollback_report = self.rollback_manager.execute_automatic_rollback(
            incident_id=report.incident_id,
            failed_candidate=candidate_meta,
            known_good_image=known_good,
            trigger_reason=reason,
        )
        report.rollback_report = rollback_report

        if rollback_report.rollback_status == DeploymentVerdict.ROLLBACK_SUCCESS:
            report.current_stage = DeploymentStage.ROLLBACK_SUCCESS
        else:
            report.current_stage = DeploymentStage.CRITICAL_ESCALATION

        report.duration_seconds = time.time() - start_time
        return report
