"""
Dimitri — Self-Healing Server (Phase 9)
Autonomous Incident Coordinator & Autonomy Gatekeeper
Coordinates self-healing recovery, code diagnostics, patch validation, staging, and administrator notifications.
"""

import datetime
import logging
import os
import time
from typing import Any, Dict, List, Optional

from approvals.approval_manager import ApprovalManager
from config import AgentConfig
from config import config as default_config
from diagnostics.diagnosis import CodeDiagnosisEngine
from diagnostics.evidence import ErrorEvidence
from metrics import (
    APPROVAL_APPROVED_TOTAL,
    APPROVAL_EXPIRED_TOTAL,
    APPROVAL_REJECTED_TOTAL,
    APPROVAL_REQUESTS_TOTAL,
    AUTONOMY_LEVEL_GAUGE,
    CODE_DIAGNOSES_HIGH_CONFIDENCE_TOTAL,
    CODE_DIAGNOSES_LOW_CONFIDENCE_TOTAL,
    CODE_DIAGNOSES_TOTAL,
    CODE_ERRORS_TOTAL,
    INCIDENT_RESOLUTION_SECONDS,
    INCIDENTS_ACTIVE,
    INCIDENTS_TOTAL,
    NOTIFICATIONS_FAILED_TOTAL,
    NOTIFICATIONS_SUCCESSFUL_TOTAL,
    NOTIFICATIONS_TOTAL,
    PATCHES_GENERATED_TOTAL,
    PATCHES_REJECTED_TOTAL,
    PATCHES_VALIDATED_TOTAL,
    RECOVERIES_FAILED_TOTAL,
    RECOVERIES_SUCCESSFUL_TOTAL,
    RECOVERY_ATTEMPTS_TOTAL,
)
from models import (
    DiagnosisResult,
    FailureType,
    Incident,
    IncidentSeverity,
    IncidentStatus,
    RecoveryAction,
)
from monitor import HealthCheckResult
from notifications.models import NotificationEventType, NotificationSeverity
from notifications.notifier import EmailNotifier, EmailNotifierProtocol
from patching.patch_engine import PatchEngine
from policy import PolicyEngine
from policy.autonomy import (
    AutonomyAction,
    AutonomyLevel,
    AutonomyPolicyEngine,
    PolicyDecisionStatus,
)
from remediation import RemediationEngine
from staging.models import DeploymentVerdict
from staging.pipeline import StagingDeploymentPipeline
from storage import IncidentStorage, SQLiteIncidentStorage
from validation.models import ValidationVerdict
from validation.pipeline import PatchValidationPipeline
from verifier import RecoveryVerifier

logger = logging.getLogger("dimitri.incident")


class IncidentManager:
    """Coordinates self-healing recovery, code diagnostics, patch lifecycle, and notifications."""

    def __init__(
        self,
        agent_config: Optional[AgentConfig] = None,
        storage: Optional[IncidentStorage] = None,
        policy_engine: Optional[PolicyEngine] = None,
        remediation_engine: Optional[RemediationEngine] = None,
        verifier: Optional[RecoveryVerifier] = None,
        diagnosis_engine: Optional[CodeDiagnosisEngine] = None,
        patch_engine: Optional[PatchEngine] = None,
        validation_pipeline: Optional[PatchValidationPipeline] = None,
        staging_pipeline: Optional[StagingDeploymentPipeline] = None,
        autonomy_policy: Optional[AutonomyPolicyEngine] = None,
        approval_manager: Optional[ApprovalManager] = None,
        notifier: Optional[EmailNotifierProtocol] = None,
    ) -> None:
        self.config = agent_config or default_config
        self.storage = storage or SQLiteIncidentStorage(self.config.sqlite_db_path)
        self.policy_engine = policy_engine or PolicyEngine()
        self.remediation_engine = remediation_engine or RemediationEngine(self.config)
        self.verifier = verifier or RecoveryVerifier(self.config)
        self.diagnosis_engine = diagnosis_engine or CodeDiagnosisEngine(
            source_root=self.config.app_source_root
        )
        self.patch_engine = patch_engine or PatchEngine(
            app_source_root=self.config.app_source_root
        )
        self.validation_pipeline = validation_pipeline or PatchValidationPipeline()
        self.staging_pipeline = staging_pipeline or StagingDeploymentPipeline()

        # Phase 9: Autonomy & Notifications
        self.autonomy_policy = autonomy_policy or AutonomyPolicyEngine(
            current_level=self.config.autonomy_level
        )
        self.approval_manager = approval_manager or ApprovalManager(
            secret_key=self.config.approval_secret_key
        )
        self.notifier = notifier or EmailNotifier(
            smtp_host=self.config.smtp_host,
            smtp_port=self.config.smtp_port,
            smtp_username=self.config.smtp_username,
            smtp_password=self.config.smtp_password,
            smtp_from=self.config.smtp_from,
            admin_email=self.config.admin_email,
            dry_run=self.config.notification_dry_run,
        )

        AUTONOMY_LEVEL_GAUGE.set(self.autonomy_policy.current_level.value)

    def _notify(
        self,
        incident: Incident,
        event_type: NotificationEventType,
        severity: NotificationSeverity,
        description: str,
        details: Optional[Dict] = None,
    ) -> None:
        """Send notification, persist audit record, and update metrics."""
        try:
            record = self.notifier.notify(
                incident_id=incident.incident_id,
                event_type=event_type,
                severity=severity,
                service=incident.service,
                description=description,
                details=details,
            )
            self.storage.save_notification(record)
            incident.notifications_sent.append(record.notification_id)

            NOTIFICATIONS_TOTAL.labels(
                service=incident.service, event_type=event_type.value
            ).inc()
            if record.status.value in ("SENT", "DRY_RUN", "THROTTLED"):
                NOTIFICATIONS_SUCCESSFUL_TOTAL.labels(service=incident.service).inc()
            elif record.status.value == "FAILED":
                NOTIFICATIONS_FAILED_TOTAL.labels(service=incident.service).inc()
        except Exception as exc:
            logger.error("Failed to send notification for %s: %s", incident.incident_id, exc)

    def handle_failure(self, health_result: HealthCheckResult) -> Incident:
        """Route failure to either Code Diagnostics or Infrastructure Recovery."""
        if health_result.is_code_error:
            return self._handle_code_error(health_result)
        return self._handle_infrastructure_failure(health_result)

    def _handle_code_error(self, health_result: HealthCheckResult) -> Incident:
        """
        Execute Phase 5 Application Code Error Diagnosis Lifecycle:
        DETECTED -> DIAGNOSING -> EVIDENCE_COLLECTED -> DIAGNOSIS_COMPLETE ->
        REPAIR_PROPOSED -> WAITING_FOR_REPAIR
        """
        service = "test-app"
        incident_id = self.storage.next_incident_id()
        payload = health_result.error_payload or {}
        exc_type = payload.get("exception_type", "UnknownError")
        exc_msg = payload.get("message", "")
        raw_tb = payload.get("traceback", "")

        # 1. Open Code Incident in DETECTED state
        incident = Incident(
            incident_id=incident_id,
            service=service,
            failure_type=FailureType.APPLICATION_CODE_ERROR,
            severity=IncidentSeverity.HIGH,
            status=IncidentStatus.DETECTED,
            detection_source=health_result.detection_source,
            description=f"Application Code Exception: {exc_type} - {exc_msg}",
            error_details=payload,
            exception_type=exc_type,
            traceback_str=raw_tb,
        )
        incident.transition_to(
            new_status=IncidentStatus.DETECTED,
            event_type="code_error_detected",
            details={"exception_type": exc_type, "message": exc_msg},
        )
        self.storage.save_incident(incident)

        INCIDENTS_TOTAL.labels(service=service, failure_type="APPLICATION_CODE_ERROR").inc()
        CODE_ERRORS_TOTAL.labels(service=service, exception_type=exc_type).inc()
        logger.warning("Code Error Incident Opened: %s for %s (%s)", incident_id, service, exc_type)

        self._notify(
            incident,
            NotificationEventType.CODE_ERROR_DETECTED,
            NotificationSeverity.WARNING,
            f"Code error detected: {exc_type} ({exc_msg})",
            {"exception_type": exc_type, "message": exc_msg, "traceback": raw_tb},
        )

        # 2. Transition to DIAGNOSING & Collect Evidence
        incident.transition_to(new_status=IncidentStatus.DIAGNOSING, event_type="code_diagnosis_started")
        evidence = ErrorEvidence(
            incident_id=incident_id,
            service=service,
            exception_type=exc_type,
            exception_message=exc_msg,
            raw_traceback=raw_tb,
            app_version="0.1.0",
            endpoint=payload.get("endpoint"),
            method=payload.get("method"),
            recent_logs=[f"{exc_type}: {exc_msg}"],
            health_state={"status": "degraded_by_exception"},
        )
        incident.evidence_data = evidence.model_dump()
        incident.transition_to(
            new_status=IncidentStatus.EVIDENCE_COLLECTED,
            event_type="evidence_collected",
            details=evidence.to_summary_dict(),
        )
        self.storage.save_incident(incident)

        # 3. Formulate Structured Diagnosis
        diagnosis = self.diagnosis_engine.diagnose(evidence)

        # 4. Transition to DIAGNOSIS_COMPLETE
        incident.source_file = diagnosis.affected_file
        incident.source_line = diagnosis.affected_line
        incident.source_function = diagnosis.affected_function
        incident.diagnosis = diagnosis.root_cause
        incident.confidence = diagnosis.confidence
        incident.confidence_category = diagnosis.confidence_category
        incident.risk_level = diagnosis.risk_level
        incident.transition_to(
            new_status=IncidentStatus.DIAGNOSIS_COMPLETE,
            event_type="diagnosis_formulated",
            details={
                "root_cause": diagnosis.root_cause,
                "confidence": diagnosis.confidence,
                "category": diagnosis.confidence_category,
                "affected_file": diagnosis.affected_file,
                "affected_line": diagnosis.affected_line,
            },
        )
        self.storage.save_incident(incident)

        CODE_DIAGNOSES_TOTAL.labels(service=service, confidence_category=diagnosis.confidence_category).inc()
        if diagnosis.confidence >= 0.90:
            CODE_DIAGNOSES_HIGH_CONFIDENCE_TOTAL.labels(service=service).inc()
        elif diagnosis.confidence < 0.70:
            CODE_DIAGNOSES_LOW_CONFIDENCE_TOTAL.labels(service=service).inc()

        self._notify(
            incident,
            NotificationEventType.CODE_DIAGNOSIS_COMPLETED,
            NotificationSeverity.INFO,
            f"Diagnosis completed: {diagnosis.root_cause} in {diagnosis.affected_file}:{diagnosis.affected_line}",
            {"affected_file": diagnosis.affected_file, "line": diagnosis.affected_line, "confidence": diagnosis.confidence},
        )

        # 5. Formulate Repair Plan & Transition to REPAIR_PROPOSED
        incident.proposed_repair = diagnosis.repair_plan.model_dump()
        incident.recovery_action = RecoveryAction.PROPOSE_CODE_REPAIR
        incident.transition_to(
            new_status=IncidentStatus.REPAIR_PROPOSED,
            event_type="repair_plan_generated",
            details={"steps_count": len(diagnosis.repair_plan.steps)},
        )

        # 6. Transition to WAITING_FOR_REPAIR
        incident.transition_to(
            new_status=IncidentStatus.WAITING_FOR_REPAIR,
            event_type="waiting_for_repair",
            result="READY_FOR_PATCH_GENERATION",
            details={"safety_notice": "Awaiting safe isolated patch generation."},
        )
        self.storage.save_incident(incident)

        # 7. Execute Safe Patch Generation Pipeline
        source_snippet = diagnosis.source_context.formatted_snippet if diagnosis.source_context else ""
        self.generate_patch_for_incident(incident, source_snippet)

        return incident

    def generate_patch_for_incident(
        self, incident: Incident, source_snippet: str = ""
    ) -> Incident:
        """
        Execute AI Patch Generation, Validation, Autonomy Verification, and Staging.
        """
        service = incident.service
        target_file = incident.source_file or "main.py"
        exc_type = incident.exception_type or "UnknownError"
        exc_msg = (incident.error_details or {}).get("message", "")
        root_cause = incident.diagnosis or "Unspecified code defect"

        # Transition to PATCH_GENERATING
        incident.transition_to(
            new_status=IncidentStatus.PATCH_GENERATING,
            event_type="patch_generation_started",
            details={"target_file": target_file, "exception_type": exc_type},
        )
        self.storage.save_incident(incident)
        PATCHES_GENERATED_TOTAL.labels(service=service).inc()

        # Call Patch Engine
        patch_result = self.patch_engine.generate_and_validate_patch(
            incident_id=incident.incident_id,
            target_file=target_file,
            exception_type=exc_type,
            error_message=exc_msg,
            root_cause=root_cause,
            source_context_snippet=source_snippet,
        )

        # Transition to PATCH_VALIDATING
        incident.transition_to(
            new_status=IncidentStatus.PATCH_VALIDATING,
            event_type="patch_validation_started",
            details={"is_valid": patch_result.validation_report.is_valid},
        )

        if patch_result.is_success and patch_result.patch:
            incident.patch_id = patch_result.patch.patch_id
            incident.patch_branch = patch_result.branch_name
            incident.patch_diff = patch_result.patch.unified_diff
            incident.patch_validation_report = patch_result.validation_report.model_dump()

            incident.transition_to(
                new_status=IncidentStatus.PATCH_PROPOSED,
                event_type="patch_validated_and_committed",
                result="ISOLATED_BRANCH_COMMITTED",
                details={
                    "patch_id": patch_result.patch.patch_id,
                    "branch_name": patch_result.branch_name,
                    "commit_sha": patch_result.commit_sha,
                },
            )
            PATCHES_VALIDATED_TOTAL.labels(service=service).inc()
            logger.info(
                "Incident %s: Patch %s PROPOSED on isolated branch %s",
                incident.incident_id,
                patch_result.patch.patch_id,
                patch_result.branch_name,
            )

            self._notify(
                incident,
                NotificationEventType.PATCH_GENERATED,
                NotificationSeverity.INFO,
                f"Patch {patch_result.patch.patch_id} generated on branch {patch_result.branch_name}",
                {"patch_id": patch_result.patch.patch_id, "branch": patch_result.branch_name},
            )

            # Phase 7: Automated Patch Testing & Sandbox Validation
            incident.transition_to(
                new_status=IncidentStatus.PATCH_TESTING,
                event_type="patch_testing_started",
                details={"patch_id": patch_result.patch.patch_id},
            )
            self.storage.save_incident(incident)

            val_report = self.validation_pipeline.validate_patch(
                incident_id=incident.incident_id,
                patch=patch_result.patch,
                app_source_dir=self.config.app_source_root,
                exception_type=incident.exception_type or "UnknownException",
            )
            incident.sandbox_validation_report = val_report.model_dump()

            if val_report.result == ValidationVerdict.PATCH_ACCEPTED:
                incident.transition_to(
                    new_status=IncidentStatus.PATCH_ACCEPTED,
                    event_type="patch_sandbox_validation_passed",
                    result="PATCH_ACCEPTED",
                    details={
                        "patch_id": patch_result.patch.patch_id,
                        "stages": [s.model_dump() for s in val_report.stage_results],
                    },
                )
                logger.info(
                    "Incident %s: Patch %s ACCEPTED by automated validation pipeline",
                    incident.incident_id,
                    patch_result.patch.patch_id,
                )
                self.storage.save_incident(incident)

                self._notify(
                    incident,
                    NotificationEventType.PATCH_VALIDATION_PASSED,
                    NotificationSeverity.INFO,
                    f"Patch {patch_result.patch.patch_id} accepted in sandbox validation",
                    {"patch_id": patch_result.patch.patch_id},
                )

                # =====================================================================
                # PHASE 9 AUTONOMY GATE: Check if DEPLOY_STAGING is permitted
                # =====================================================================
                autonomy_decision = self.autonomy_policy.evaluate_action(AutonomyAction.DEPLOY_STAGING)
                is_approved = self.approval_manager.is_action_approved(incident.incident_id, "DEPLOY_STAGING")

                if autonomy_decision.decision == PolicyDecisionStatus.APPROVAL_REQUIRED and not is_approved:
                    app_record = self.approval_manager.request_approval(
                        incident_id=incident.incident_id,
                        requested_action="DEPLOY_STAGING",
                        required_level=autonomy_decision.required_level.value,
                        current_level=autonomy_decision.current_level.value,
                        timeout_seconds=self.config.approval_timeout_seconds,
                    )
                    self.storage.save_approval(app_record)
                    incident.approval_id = app_record.approval_id

                    incident.transition_to(
                        new_status=IncidentStatus.WAITING_FOR_APPROVAL,
                        event_type="waiting_for_staging_approval",
                        result="APPROVAL_REQUIRED",
                        details={"approval_id": app_record.approval_id, "required_level": autonomy_decision.required_level.value},
                    )
                    self.storage.save_incident(incident)

                    APPROVAL_REQUESTS_TOTAL.labels(service=service, action="DEPLOY_STAGING").inc()
                    self._notify(
                        incident,
                        NotificationEventType.APPROVAL_REQUIRED,
                        NotificationSeverity.WARNING,
                        f"Action DEPLOY_STAGING requires human approval (Current Level {autonomy_decision.current_level.value}, Requires Level {autonomy_decision.required_level.value}).",
                        {"approval_id": app_record.approval_id, "token": app_record.approval_token},
                    )
                    logger.info("Incident %s placed in WAITING_FOR_APPROVAL for Staging Deployment.", incident.incident_id)
                    return incident

                # If allowed or approved, execute Staging Deployment
                incident.transition_to(
                    new_status=IncidentStatus.STAGING_DEPLOYMENT,
                    event_type="staging_deployment_started",
                    details={"patch_id": patch_result.patch.patch_id},
                )
                self.storage.save_incident(incident)

                self._notify(
                    incident,
                    NotificationEventType.STAGING_DEPLOYED,
                    NotificationSeverity.INFO,
                    f"Candidate staging deployment initiated for patch {patch_result.patch.patch_id}",
                )

                # Create isolated workspace for staging deployment build
                ws = self.patch_engine.git_manager.create_isolated_workspace(incident.incident_id)
                stg_commit = self.patch_engine.git_manager.apply_patch_and_commit(ws, patch_result.patch)

                staging_report = self.staging_pipeline.run_staging_deployment(
                    incident_id=incident.incident_id,
                    workspace_path=ws.workspace_path,
                    git_commit=stg_commit,
                    patch=patch_result.patch,
                    exception_type=incident.exception_type or "UnknownException",
                )
                self.patch_engine.git_manager.cleanup_workspace(ws)
                incident.staging_deployment_report = staging_report.model_dump()
                if staging_report.rollback_report:
                    incident.rollback_report = staging_report.rollback_report.model_dump()

                if staging_report.verdict == DeploymentVerdict.STAGING_VALIDATED:
                    incident.transition_to(
                        new_status=IncidentStatus.STAGING_VALIDATED,
                        event_type="staging_deployment_validated",
                        result="STAGING_VALIDATED",
                        details={"candidate_image": staging_report.candidate_image.image_tag},
                    )
                    logger.info("Incident %s: Staging Deployment VALIDATED (%s)", incident.incident_id, staging_report.candidate_image.image_tag)
                    self._notify(
                        incident,
                        NotificationEventType.STAGING_VALIDATED,
                        NotificationSeverity.INFO,
                        f"Candidate image {staging_report.candidate_image.image_tag} successfully validated on staging.",
                    )
                else:
                    self._notify(
                        incident,
                        NotificationEventType.STAGING_FAILED,
                        NotificationSeverity.ERROR,
                        f"Staging deployment failed for {staging_report.candidate_image.image_tag}",
                        {"reasons": staging_report.failure_reasons},
                    )
                    if staging_report.rollback_report and staging_report.rollback_report.rollback_status == DeploymentVerdict.ROLLBACK_SUCCESS:
                        incident.transition_to(
                            new_status=IncidentStatus.ROLLED_BACK,
                            event_type="staging_rollback_succeeded",
                            result="ROLLED_BACK",
                            details={"restored_image": staging_report.rollback_report.restored_image},
                        )
                        logger.warning("Incident %s: Staging Rolled Back to %s", incident.incident_id, staging_report.rollback_report.restored_image)
                        self._notify(
                            incident,
                            NotificationEventType.STAGING_ROLLBACK_SUCCEEDED,
                            NotificationSeverity.INFO,
                            f"Staging automatically restored to known-good image {staging_report.rollback_report.restored_image}",
                        )
                    else:
                        incident.transition_to(
                            new_status=IncidentStatus.CRITICAL_ESCALATION,
                            event_type="staging_rollback_failed",
                            result="CRITICAL_ESCALATION",
                            details={"reasons": staging_report.failure_reasons},
                        )
                        logger.critical("Incident %s: Critical Escalation - Staging Rollback Failed", incident.incident_id)
                        self._notify(
                            incident,
                            NotificationEventType.CRITICAL_ESCALATION,
                            NotificationSeverity.CRITICAL,
                            f"Critical Escalation: Staging rollback failed for incident {incident.incident_id}.",
                            {"reasons": staging_report.failure_reasons},
                        )
            else:
                incident.transition_to(
                    new_status=IncidentStatus.PATCH_REJECTED,
                    event_type="patch_sandbox_validation_failed",
                    result="PATCH_REJECTED",
                    details={"reasons": val_report.failure_reasons},
                )
                logger.warning("Incident %s: Patch %s REJECTED during sandbox testing: %s", incident.incident_id, patch_result.patch.patch_id, val_report.failure_reasons)
                self._notify(
                    incident,
                    NotificationEventType.PATCH_VALIDATION_FAILED,
                    NotificationSeverity.WARNING,
                    f"Patch {patch_result.patch.patch_id} failed sandbox validation: {val_report.failure_reasons}",
                )
        else:
            incident.patch_validation_report = patch_result.validation_report.model_dump()
            incident.transition_to(
                new_status=IncidentStatus.PATCH_REJECTED,
                event_type="patch_validation_failed",
                result="REJECTED_BY_VALIDATOR",
                details={"errors": patch_result.validation_report.errors},
            )
            PATCHES_REJECTED_TOTAL.labels(service=service).inc()
            logger.warning("Incident %s: Patch REJECTED: %s", incident.incident_id, patch_result.message)
            self._notify(
                incident,
                NotificationEventType.PATCH_VALIDATION_FAILED,
                NotificationSeverity.WARNING,
                f"Patch generation rejected: {patch_result.message}",
            )

        self.storage.save_incident(incident)
        return incident

    def _handle_infrastructure_failure(self, health_result: HealthCheckResult) -> Incident:
        """Phase 4 Infrastructure failure handling with container restart & Phase 9 autonomy checks."""
        service = "test-app"
        active_incident = self.storage.get_active_incident(service)

        if not active_incident:
            incident_id = self.storage.next_incident_id()
            active_incident = Incident(
                incident_id=incident_id,
                service=service,
                failure_type=FailureType.APPLICATION_UNHEALTHY,
                severity=IncidentSeverity.HIGH,
                status=IncidentStatus.DETECTED,
                detection_source=health_result.detection_source,
                description=f"Failure detected: {health_result.failure_reason}",
                error_details=health_result.details,
            )
            active_incident.transition_to(
                new_status=IncidentStatus.DETECTED,
                event_type="incident_created",
                details=health_result.details,
            )
            self.storage.save_incident(active_incident)
            INCIDENTS_TOTAL.labels(service=service, failure_type="APPLICATION_UNHEALTHY").inc()
            INCIDENTS_ACTIVE.labels(service=service).set(1)
            logger.warning("New Incident Opened: %s for %s", incident_id, service)

            self._notify(
                active_incident,
                NotificationEventType.INCIDENT_DETECTED,
                NotificationSeverity.WARNING,
                f"Infrastructure failure detected on {service}: {health_result.failure_reason}",
            )

        start_time = time.time()
        incident = active_incident

        if incident.status in (IncidentStatus.ESCALATED, IncidentStatus.WAITING_FOR_APPROVAL):
            return incident

        incident.transition_to(new_status=IncidentStatus.DIAGNOSING, event_type="diagnosis_started")
        diagnosis = self._diagnose_infrastructure(health_result)
        incident.failure_type = diagnosis.failure_type
        incident.diagnosis = diagnosis.root_cause
        incident.recovery_action = diagnosis.recommended_action
        incident.transition_to(
            new_status=IncidentStatus.DIAGNOSING,
            event_type="diagnosis_completed",
            details=diagnosis.model_dump(),
        )
        self.storage.save_incident(incident)

        # Autonomy check for Infrastructure recovery (e.g. RESTART_CONTAINER)
        autonomy_action = (
            AutonomyAction.RESTART_CONTAINER
            if diagnosis.recommended_action == RecoveryAction.RESTART_CONTAINER
            else AutonomyAction.RETRY_HEALTH_CHECK
        )
        autonomy_decision = self.autonomy_policy.evaluate_action(autonomy_action)
        is_approved = self.approval_manager.is_action_approved(incident.incident_id, autonomy_action.value)

        if autonomy_decision.decision == PolicyDecisionStatus.APPROVAL_REQUIRED and not is_approved:
            app_rec = self.approval_manager.request_approval(
                incident_id=incident.incident_id,
                requested_action=autonomy_action.value,
                required_level=autonomy_decision.required_level.value,
                current_level=autonomy_decision.current_level.value,
                timeout_seconds=self.config.approval_timeout_seconds,
            )
            self.storage.save_approval(app_rec)
            incident.approval_id = app_rec.approval_id

            incident.transition_to(
                new_status=IncidentStatus.WAITING_FOR_APPROVAL,
                event_type="waiting_for_infrastructure_approval",
                result="APPROVAL_REQUIRED",
                details={"approval_id": app_rec.approval_id, "required_level": autonomy_decision.required_level.value},
            )
            self.storage.save_incident(incident)

            APPROVAL_REQUESTS_TOTAL.labels(service=service, action=autonomy_action.value).inc()
            self._notify(
                incident,
                NotificationEventType.APPROVAL_REQUIRED,
                NotificationSeverity.WARNING,
                f"Action {autonomy_action.value} requires human approval (Current Level {autonomy_decision.current_level.value}, Requires Level {autonomy_decision.required_level.value}).",
                {"approval_id": app_rec.approval_id, "token": app_rec.approval_token},
            )
            logger.info("Incident %s placed in WAITING_FOR_APPROVAL for %s.", incident.incident_id, autonomy_action.value)
            return incident

        policy_decision = self.policy_engine.evaluate_action(
            action=diagnosis.recommended_action,
            service=service,
            incident=incident,
        )
        if not policy_decision.is_allowed:
            incident.transition_to(
                new_status=IncidentStatus.ESCALATED,
                event_type="policy_rejection_escalation",
                result="REJECTED_BY_POLICY",
                details=policy_decision.model_dump(),
            )
            self.storage.save_incident(incident)
            RECOVERIES_FAILED_TOTAL.labels(service=service, action=diagnosis.recommended_action.value).inc()
            INCIDENTS_ACTIVE.labels(service=service).set(0)
            self._notify(
                incident,
                NotificationEventType.INFRASTRUCTURE_RECOVERY_FAILED,
                NotificationSeverity.ERROR,
                f"Infrastructure recovery rejected by policy: {policy_decision.reason}",
            )
            return incident

        action = diagnosis.recommended_action
        RECOVERY_ATTEMPTS_TOTAL.labels(service=service, action=action.value).inc()
        self._notify(
            incident,
            NotificationEventType.INFRASTRUCTURE_RECOVERY_STARTED,
            NotificationSeverity.INFO,
            f"Remediation action {action.value} started on {service}",
        )

        remediation_result = self.remediation_engine.execute_recovery(incident, action)
        self.storage.save_incident(incident)

        if incident.status == IncidentStatus.ESCALATED:
            RECOVERIES_FAILED_TOTAL.labels(service=service, action=action.value).inc()
            INCIDENTS_ACTIVE.labels(service=service).set(0)
            self._notify(
                incident,
                NotificationEventType.INFRASTRUCTURE_RECOVERY_FAILED,
                NotificationSeverity.ERROR,
                f"Remediation failed: {remediation_result.error_message}",
            )
            return incident

        if not remediation_result.success:
            if incident.recovery_attempts >= self.config.max_recovery_attempts:
                incident.transition_to(
                    new_status=IncidentStatus.ESCALATED,
                    event_type="incident_escalated",
                    result="MAX_ATTEMPTS_EXCEEDED",
                )
                RECOVERIES_FAILED_TOTAL.labels(service=service, action=action.value).inc()
                INCIDENTS_ACTIVE.labels(service=service).set(0)
                self._notify(
                    incident,
                    NotificationEventType.INFRASTRUCTURE_RECOVERY_FAILED,
                    NotificationSeverity.CRITICAL,
                    f"Max recovery attempts ({self.config.max_recovery_attempts}) exceeded.",
                )
            self.storage.save_incident(incident)
            return incident

        verification_result = self.verifier.verify_recovery(incident)
        self.storage.save_incident(incident)

        if verification_result.is_recovered:
            resolution_seconds = max(1.0, time.time() - start_time)
            INCIDENT_RESOLUTION_SECONDS.labels(service=service).observe(resolution_seconds)
            RECOVERIES_SUCCESSFUL_TOTAL.labels(service=service, action=action.value).inc()
            INCIDENTS_ACTIVE.labels(service=service).set(0)
            logger.info("Incident %s successfully RESOLVED in %.1fs.", incident.incident_id, resolution_seconds)
            self._notify(
                incident,
                NotificationEventType.INFRASTRUCTURE_RECOVERY_SUCCEEDED,
                NotificationSeverity.INFO,
                f"Incident {incident.incident_id} successfully resolved via {action.value}.",
            )
        else:
            if incident.recovery_attempts >= self.config.max_recovery_attempts:
                incident.transition_to(
                    new_status=IncidentStatus.ESCALATED,
                    event_type="incident_escalated",
                    result="VERIFICATION_FAILED_MAX_ATTEMPTS",
                )
                RECOVERIES_FAILED_TOTAL.labels(service=service, action=action.value).inc()
                INCIDENTS_ACTIVE.labels(service=service).set(0)
                self._notify(
                    incident,
                    NotificationEventType.INFRASTRUCTURE_RECOVERY_FAILED,
                    NotificationSeverity.ERROR,
                    f"Verification failed after recovery attempts.",
                )
            self.storage.save_incident(incident)

        return incident

    def _diagnose_infrastructure(self, health_result: HealthCheckResult) -> DiagnosisResult:
        reason = health_result.failure_reason or "Health probe failure"
        if health_result.status_code == 503 or "503" in reason:
            return DiagnosisResult(
                failure_type=FailureType.APPLICATION_UNHEALTHY,
                root_cause="APPLICATION_HEALTHCHECK_FAILED_503",
                confidence=1.0,
                recommended_action=RecoveryAction.RESTART_CONTAINER,
                details={"reason": reason, "status_code": health_result.status_code},
            )
        elif health_result.detection_source == "connection_failure":
            return DiagnosisResult(
                failure_type=FailureType.PROCESS_CRASH,
                root_cause="APPLICATION_PROCESS_UNREACHABLE",
                confidence=1.0,
                recommended_action=RecoveryAction.RESTART_CONTAINER,
                details={"reason": reason},
            )
        else:
            return DiagnosisResult(
                failure_type=FailureType.APPLICATION_UNHEALTHY,
                root_cause="UNKNOWN_SERVICE_DEGRADATION",
                confidence=0.8,
                recommended_action=RecoveryAction.RESTART_CONTAINER,
                details={"reason": reason, "status_code": health_result.status_code},
            )
