"""
Dimitri — Self-Healing Server (Phase 10)
Master Production Deployment, Canary Rollout & Automatic Rollback Pipeline
"""

import logging
import re
import time
import uuid
from typing import Dict, List, Optional
from approvals.approval_manager import ApprovalManager
from approvals.models import ApprovalStatus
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
from production.production_deployer import ProductionDeployer
from production.production_rollback_manager import ProductionRollbackManager

logger = logging.getLogger("dimitri.production.pipeline")

DB_CHANGE_PATTERNS = [
    re.compile(r"(CREATE\s+TABLE|ALTER\s+TABLE|DROP\s+TABLE|ADD\s+COLUMN)", re.IGNORECASE),
    re.compile(r"(alembic|migration|migrations/)", re.IGNORECASE),
]

CONFIG_CHANGE_PATTERNS = [
    re.compile(r"(\.env|docker-compose|/etc/|daemon\.json|id_rsa|\.pem)", re.IGNORECASE),
]


class ProductionDeploymentPipeline:
    """Orchestrates end-to-end controlled production deployments with strict multi-layer safety gates."""

    def __init__(
        self,
        canary_manager: Optional[CanaryManager] = None,
        production_deployer: Optional[ProductionDeployer] = None,
        rollback_manager: Optional[ProductionRollbackManager] = None,
        deployment_lock: Optional[DeploymentLock] = None,
        config: Optional[ProductionConfig] = None,
    ) -> None:
        self.config = config or ProductionConfig()
        self.canary_manager = canary_manager or CanaryManager(self.config)
        self.production_deployer = production_deployer or ProductionDeployer(self.config)
        self.rollback_manager = rollback_manager or ProductionRollbackManager(self.config)
        self.deployment_lock = deployment_lock or DeploymentLock()
        self._deployment_history: Dict[str, ProductionDeploymentReport] = {}

    def _check_db_and_config_safety(self, patch: Optional[CodePatchProposal]) -> Optional[str]:
        """Verify patch contains zero destructive database or sensitive config changes."""
        if not patch:
            return None

        diff_text = patch.unified_diff or ""
        target_file = patch.target_file or ""

        for pattern in DB_CHANGE_PATTERNS:
            if pattern.search(diff_text) or pattern.search(target_file):
                return "DATABASE_CHANGE_REQUIRES_MANUAL_REVIEW"

        for pattern in CONFIG_CHANGE_PATTERNS:
            if pattern.search(target_file) or pattern.search(diff_text):
                return "CONFIGURATION_CHANGE_REQUIRES_MANUAL_REVIEW"

        return None

    def run_production_deployment(
        self,
        incident_id: str,
        approval_id: str,
        repair_commit: str,
        candidate_image_digest: str,
        autonomy_policy: AutonomyPolicyEngine,
        approval_manager: ApprovalManager,
        is_staging_validated: bool,
        patch: Optional[CodePatchProposal] = None,
        canary_monitoring_seconds: Optional[float] = None,
        production_monitoring_seconds: Optional[float] = None,
    ) -> ProductionDeploymentReport:
        """
        Execute full multi-gate production deployment workflow:
        Policy Check -> Approval Check -> DB/Config Safety -> Lock -> Snapshot ->
        Canary Deployment -> Canary Validation -> Production Rollout -> Post-Monitoring -> Verdict.
        """
        deployment_id = f"PROD-DEP-{int(time.time())}-{uuid.uuid4().hex[:6].upper()}"
        start_time = time.time()

        # Idempotency Check: if identical deployment exists, return existing record
        idempotency_key = f"{incident_id}:{repair_commit}:{candidate_image_digest}"
        if idempotency_key in self._deployment_history:
            logger.info("Returning existing idempotent production deployment report for %s", idempotency_key)
            return self._deployment_history[idempotency_key]

        report = ProductionDeploymentReport(
            deployment_id=deployment_id,
            incident_id=incident_id,
            approval_id=approval_id,
            repair_commit=repair_commit,
            candidate_image_digest=candidate_image_digest,
            current_stage=ProductionDeploymentStage.REQUESTED,
            started_at=start_time,
        )

        # =====================================================================
        # GATE 1: Autonomy Policy Check (Level 5 Required & Enabled)
        # =====================================================================
        report.current_stage = ProductionDeploymentStage.POLICY_CHECK
        if autonomy_policy.current_level < AutonomyLevel.PRODUCTION_AUTONOMY:
            report.verdict = ProductionDeploymentVerdict.REJECTED
            report.failure_reasons.append("AUTONOMY_LEVEL_BELOW_PRODUCTION")
            report.completed_at = time.time()
            report.duration_seconds = report.completed_at - start_time
            logger.warning("Production deployment REJECTED: Current autonomy level %s < LEVEL 5.", autonomy_policy.current_level.name)
            return report

        policy_decision = autonomy_policy.evaluate_action(AutonomyAction.DEPLOY_PRODUCTION)
        if policy_decision.decision == PolicyDecisionStatus.FORBIDDEN:
            report.verdict = ProductionDeploymentVerdict.REJECTED
            report.failure_reasons.append(policy_decision.reason)
            report.completed_at = time.time()
            report.duration_seconds = report.completed_at - start_time
            logger.warning("Production deployment REJECTED by policy: %s", policy_decision.reason)
            return report

        # =====================================================================
        # GATE 2: Staging Validation Prerequisite Check
        # =====================================================================
        if not is_staging_validated:
            report.verdict = ProductionDeploymentVerdict.REJECTED
            report.failure_reasons.append("STAGING_NOT_VALIDATED")
            report.completed_at = time.time()
            report.duration_seconds = report.completed_at - start_time
            logger.warning("Production deployment REJECTED: Candidate has not passed staging validation.")
            return report

        # =====================================================================
        # GATE 3: Database & Config Safety Guard
        # =====================================================================
        safety_violation = self._check_db_and_config_safety(patch)
        if safety_violation:
            report.verdict = ProductionDeploymentVerdict.REJECTED
            report.failure_reasons.append(safety_violation)
            report.completed_at = time.time()
            report.duration_seconds = report.completed_at - start_time
            logger.warning("Production deployment REJECTED by safety guard: %s", safety_violation)
            return report

        # =====================================================================
        # GATE 4: Mandatory Human Approval Check (Digest & Commit Binding)
        # =====================================================================
        report.current_stage = ProductionDeploymentStage.APPROVAL_CHECK
        approval_record = approval_manager.get_approval(approval_id)
        if not approval_record:
            report.verdict = ProductionDeploymentVerdict.REJECTED
            report.failure_reasons.append("APPROVAL_RECORD_NOT_FOUND")
            report.completed_at = time.time()
            report.duration_seconds = report.completed_at - start_time
            return report

        if approval_record.status != ApprovalStatus.APPROVED or approval_record.is_expired():
            report.verdict = ProductionDeploymentVerdict.REJECTED
            report.failure_reasons.append(f"APPROVAL_INVALID_OR_EXPIRED (Status: {approval_record.status.value})")
            report.completed_at = time.time()
            report.duration_seconds = report.completed_at - start_time
            return report

        if approval_record.incident_id != incident_id:
            report.verdict = ProductionDeploymentVerdict.REJECTED
            report.failure_reasons.append("APPROVAL_INCIDENT_MISMATCH")
            report.completed_at = time.time()
            report.duration_seconds = report.completed_at - start_time
            return report

        approved_digest = approval_record.metadata.get("image_digest")
        if approved_digest and approved_digest != candidate_image_digest:
            report.verdict = ProductionDeploymentVerdict.REJECTED
            report.failure_reasons.append(f"IMAGE_DIGEST_MISMATCH (Approved: {approved_digest}, Candidate: {candidate_image_digest})")
            report.completed_at = time.time()
            report.duration_seconds = report.completed_at - start_time
            logger.critical("Security Alert: Production deployment image digest does not match approved digest!")
            return report

        # =====================================================================
        # GATE 5: Acquire Deployment Lock (Mutual Exclusion)
        # =====================================================================
        try:
            self.deployment_lock.acquire(deployment_id)
        except DeploymentLockError as exc:
            report.verdict = ProductionDeploymentVerdict.REJECTED
            report.failure_reasons.append("DEPLOYMENT_ALREADY_IN_PROGRESS")
            report.completed_at = time.time()
            report.duration_seconds = report.completed_at - start_time
            return report

        try:
            # =================================================================
            # STAGE 1: Record Pre-Deployment Snapshot
            # =================================================================
            report.current_stage = ProductionDeploymentStage.SNAPSHOT_RECORDED
            snapshot = self.production_deployer.capture_pre_deployment_snapshot(
                incident_id=incident_id,
                approval_id=approval_id,
                git_commit=repair_commit,
            )
            report.pre_snapshot = snapshot

            # =================================================================
            # STAGE 2: Canary Deployment & Monitoring
            # =================================================================
            report.current_stage = ProductionDeploymentStage.CANARY_STARTING
            canary_report = self.canary_manager.run_canary_validation(
                incident_id=incident_id,
                image_digest=candidate_image_digest,
                monitoring_seconds=canary_monitoring_seconds,
            )
            report.canary_report = canary_report

            if canary_report.verdict != ProductionDeploymentVerdict.CANARY_VALIDATED:
                report.current_stage = ProductionDeploymentStage.CANARY_FAILED
                report.verdict = ProductionDeploymentVerdict.CANARY_FAILED
                report.failure_reasons.extend(canary_report.failure_reasons)
                report.completed_at = time.time()
                report.duration_seconds = report.completed_at - start_time
                logger.warning("Canary validation failed; production container untouched.")
                self._deployment_history[idempotency_key] = report
                return report

            report.current_stage = ProductionDeploymentStage.CANARY_VALIDATED
            logger.info("Canary validated; proceeding to production container rollout...")

            # =================================================================
            # STAGE 3: Production Container Rollout
            # =================================================================
            report.current_stage = ProductionDeploymentStage.PRODUCTION_ROLLOUT
            rollout_ok, new_container_id, rollout_errors = self.production_deployer.replace_production_container(
                candidate_image=candidate_image_digest
            )

            if not rollout_ok:
                report.current_stage = ProductionDeploymentStage.ROLLING_BACK
                logger.error("Production rollout failed (%s); triggering automatic rollback...", rollout_errors)
                rollback_report = self.rollback_manager.execute_production_rollback(
                    incident_id=incident_id,
                    failed_image_digest=candidate_image_digest,
                    snapshot=snapshot,
                    trigger_reason=f"Rollout failed: {rollout_errors}",
                )
                report.rollback_report = rollback_report
                report.verdict = rollback_report.rollback_status
                report.failure_reasons.extend(rollout_errors)
                report.completed_at = time.time()
                report.duration_seconds = report.completed_at - start_time
                self._deployment_history[idempotency_key] = report
                return report

            # =================================================================
            # STAGE 4: Post-Deployment Sustained Stability Monitoring
            # =================================================================
            report.current_stage = ProductionDeploymentStage.POST_DEPLOYMENT_MONITORING
            stability_ok, post_errors = self.production_deployer.monitor_production_stability(
                monitoring_seconds=production_monitoring_seconds
            )

            if not stability_ok:
                report.current_stage = ProductionDeploymentStage.ROLLING_BACK
                logger.error("Production post-deployment monitoring failed (%s); triggering automatic rollback...", post_errors)
                rollback_report = self.rollback_manager.execute_production_rollback(
                    incident_id=incident_id,
                    failed_image_digest=candidate_image_digest,
                    snapshot=snapshot,
                    trigger_reason=f"Post-deployment stability failure: {post_errors}",
                )
                report.rollback_report = rollback_report
                report.verdict = rollback_report.rollback_status
                report.failure_reasons.extend(post_errors)
                report.completed_at = time.time()
                report.duration_seconds = report.completed_at - start_time
                self._deployment_history[idempotency_key] = report
                return report

            # =================================================================
            # STAGE 5: Production Validated & Completed
            # =================================================================
            report.current_stage = ProductionDeploymentStage.PRODUCTION_VALIDATED
            report.verdict = ProductionDeploymentVerdict.PRODUCTION_VALIDATED
            report.post_monitoring_status = "PASS"
            report.completed_at = time.time()
            report.duration_seconds = report.completed_at - start_time
            logger.info("PRODUCTION DEPLOYMENT VALIDATED & COMPLETED for Incident %s in %.1fs.", incident_id, report.duration_seconds)
            self._deployment_history[idempotency_key] = report
            return report

        finally:
            self.deployment_lock.release(deployment_id)
            self.canary_manager.stop_canary()
