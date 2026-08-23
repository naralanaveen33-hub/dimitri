"""
Dimitri — Self-Healing Server (Phase 6)
Incident Manager & Autonomous Diagnostics / Patching Coordinator
"""

import datetime
import logging
import time
from typing import Optional

from config import AgentConfig, config as default_config
from diagnostics.diagnosis import CodeDiagnosisEngine
from diagnostics.evidence import ErrorEvidence
from metrics import (
    CODE_DIAGNOSES_HIGH_CONFIDENCE_TOTAL,
    CODE_DIAGNOSES_LOW_CONFIDENCE_TOTAL,
    CODE_DIAGNOSES_TOTAL,
    CODE_ERRORS_TOTAL,
    INCIDENTS_ACTIVE,
    INCIDENTS_TOTAL,
    INCIDENT_RESOLUTION_SECONDS,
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
from patching.patch_engine import PatchEngine
from policy import PolicyEngine
from remediation import RemediationEngine
from staging.models import DeploymentVerdict
from staging.pipeline import StagingDeploymentPipeline
from storage import IncidentStorage, SQLiteIncidentStorage
from validation.models import ValidationVerdict
from validation.pipeline import PatchValidationPipeline
from verifier import RecoveryVerifier

logger = logging.getLogger("dimitri.incident")


class IncidentManager:
    """Coordinates self-healing recovery, code diagnostics, and AI patch generation."""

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

        # 7. Execute Phase 6 Safe Patch Generation Pipeline
        source_snippet = diagnosis.source_context.formatted_snippet if diagnosis.source_context else ""
        self.generate_patch_for_incident(incident, source_snippet)

        return incident

    def generate_patch_for_incident(
        self, incident: Incident, source_snippet: str = ""
    ) -> Incident:
        """
        Execute Phase 6 AI Patch Generation, Multi-Stage Validation, and Isolated Git Commit.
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
            # Patch Approved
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

                # Phase 8: Controlled Staging Deployment & Automatic Rollback
                incident.transition_to(
                    new_status=IncidentStatus.STAGING_DEPLOYMENT,
                    event_type="staging_deployment_started",
                    details={"patch_id": patch_result.patch.patch_id},
                )
                self.storage.save_incident(incident)

                staging_report = self.staging_pipeline.run_staging_deployment(
                    incident_id=incident.incident_id,
                    workspace_path=self.config.app_source_root or "/app_source",
                    git_commit=val_report.patch_commit or "HEAD",
                    patch=patch_result.patch,
                    exception_type=incident.exception_type or "UnknownException",
                )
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
                    logger.info(
                        "Incident %s: Staging Deployment VALIDATED (%s)",
                        incident.incident_id,
                        staging_report.candidate_image.image_tag,
                    )
                else:
                    if staging_report.rollback_report and staging_report.rollback_report.rollback_status == DeploymentVerdict.ROLLBACK_SUCCESS:
                        incident.transition_to(
                            new_status=IncidentStatus.ROLLED_BACK,
                            event_type="staging_rollback_succeeded",
                            result="ROLLED_BACK",
                            details={"restored_image": staging_report.rollback_report.restored_image},
                        )
                        logger.warning(
                            "Incident %s: Staging Rolled Back to %s",
                            incident.incident_id,
                            staging_report.rollback_report.restored_image,
                        )
                    else:
                        incident.transition_to(
                            new_status=IncidentStatus.CRITICAL_ESCALATION,
                            event_type="staging_rollback_failed",
                            result="CRITICAL_ESCALATION",
                            details={"reasons": staging_report.failure_reasons},
                        )
                        logger.critical(
                            "Incident %s: Critical Escalation - Staging Rollback Failed",
                            incident.incident_id,
                        )
            else:
                incident.transition_to(
                    new_status=IncidentStatus.PATCH_REJECTED,
                    event_type="patch_sandbox_validation_failed",
                    result="PATCH_REJECTED",
                    details={"reasons": val_report.failure_reasons},
                )
                logger.warning(
                    "Incident %s: Patch %s REJECTED during sandbox testing: %s",
                    incident.incident_id,
                    patch_result.patch.patch_id,
                    val_report.failure_reasons,
                )
        else:
            # Patch Rejected
            incident.patch_validation_report = patch_result.validation_report.model_dump()
            incident.transition_to(
                new_status=IncidentStatus.PATCH_REJECTED,
                event_type="patch_validation_failed",
                result="REJECTED_BY_VALIDATOR",
                details={"errors": patch_result.validation_report.errors},
            )
            PATCHES_REJECTED_TOTAL.labels(service=service).inc()
            logger.warning("Incident %s: Patch REJECTED: %s", incident.incident_id, patch_result.message)

        self.storage.save_incident(incident)
        return incident

    def _handle_infrastructure_failure(self, health_result: HealthCheckResult) -> Incident:
        """Phase 4 Infrastructure failure handling with container restart."""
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

        start_time = time.time()
        incident = active_incident

        if incident.status == IncidentStatus.ESCALATED:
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
            return incident

        action = diagnosis.recommended_action
        RECOVERY_ATTEMPTS_TOTAL.labels(service=service, action=action.value).inc()

        remediation_result = self.remediation_engine.execute_recovery(incident, action)
        self.storage.save_incident(incident)

        if incident.status == IncidentStatus.ESCALATED:
            RECOVERIES_FAILED_TOTAL.labels(service=service, action=action.value).inc()
            INCIDENTS_ACTIVE.labels(service=service).set(0)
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
        else:
            if incident.recovery_attempts >= self.config.max_recovery_attempts:
                incident.transition_to(
                    new_status=IncidentStatus.ESCALATED,
                    event_type="incident_escalated",
                    result="VERIFICATION_FAILED_MAX_ATTEMPTS",
                )
                RECOVERIES_FAILED_TOTAL.labels(service=service, action=action.value).inc()
                INCIDENTS_ACTIVE.labels(service=service).set(0)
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
