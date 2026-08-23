"""
Dimitri — Self-Healing Server (Phase 8)
Automatic Rollback Engine & Recovery Verification
"""

import logging
import os
import time
from typing import Optional
from staging.deployment_manager import DeploymentManager
from staging.models import (
    DeploymentStageResult,
    DeploymentVerdict,
    ImageMetadata,
    RollbackReport,
    StageExecutionStatus,
)

logger = logging.getLogger("dimitri.staging.rollback")


class RollbackManager:
    """Safely and autonomously rolls back the staging environment to the previous known-good image."""

    def __init__(self, deployment_manager: Optional[DeploymentManager] = None) -> None:
        self.deployment_manager = deployment_manager or DeploymentManager()

    def execute_automatic_rollback(
        self,
        incident_id: str,
        failed_candidate: ImageMetadata,
        known_good_image: ImageMetadata,
        trigger_reason: str,
    ) -> RollbackReport:
        """
        Execute automatic rollback:
        1. Stop failed candidate.
        2. Re-deploy known-good image.
        3. Verify health of restored image.
        4. Record verdict (ROLLBACK_SUCCESS or ROLLBACK_FAILED / CRITICAL_ESCALATION).
        """
        start_time = time.time()
        logger.warning(
            "INITIATING AUTOMATIC ROLLBACK for %s: Reverting from %s to Known-Good %s (Trigger: %s)",
            incident_id,
            failed_candidate.image_tag,
            known_good_image.image_tag,
            trigger_reason,
        )

        report = RollbackReport(
            incident_id=incident_id,
            candidate_image=failed_candidate.image_tag,
            restored_image=known_good_image.image_tag,
            rollback_trigger_reason=trigger_reason,
            rollback_status=DeploymentVerdict.ROLLBACK_FAILED,
        )

        # 1. Stop failed candidate container
        logger.info("Stopping failed candidate container %s...", self.deployment_manager.config.container_name)
        self.deployment_manager.stop_staging()

        # 2. Deploy previous known-good image
        deploy_res = self.deployment_manager.deploy_image(known_good_image)
        report.stage_results.append(deploy_res)
        report.container_id = deploy_res.details.get("container_id")

        if deploy_res.status != StageExecutionStatus.PASS:
            report.duration_seconds = time.time() - start_time
            logger.critical("CRITICAL ESCALATION: Rollback failed to deploy known-good image: %s", deploy_res.message)
            return report

        # 3. Verify health of restored image
        health_res = self.deployment_manager.verify_staging_health(probes_required=3)
        report.stage_results.append(health_res)

        if health_res.status == StageExecutionStatus.PASS:
            report.health_verified = True
            report.regression_verified = True
            report.rollback_status = DeploymentVerdict.ROLLBACK_SUCCESS
            duration = time.time() - start_time
            report.duration_seconds = duration
            logger.info(
                "AUTOMATIC ROLLBACK SUCCESS in %.2fs: Staging successfully restored to %s",
                duration,
                known_good_image.image_tag,
            )
            return report
        else:
            report.duration_seconds = time.time() - start_time
            logger.critical("CRITICAL ESCALATION: Known-good image failed health verification after rollback: %s", health_res.message)
            return report
