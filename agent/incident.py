"""
Dimitri — Self-Healing Server (Phase 4)
Incident Manager & Autonomous Self-Healing Coordinator
"""

import datetime
import logging
import time
from typing import Optional

from config import AgentConfig, config as default_config
from metrics import (
    INCIDENTS_ACTIVE,
    INCIDENTS_TOTAL,
    INCIDENT_RESOLUTION_SECONDS,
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
from policy import PolicyEngine
from remediation import RemediationEngine
from storage import IncidentStorage, SQLiteIncidentStorage
from verifier import RecoveryVerifier

logger = logging.getLogger("dimitri.incident")


class IncidentManager:
    """Coordinates deterministic self-healing lifecycle for Dimitri."""

    def __init__(
        self,
        agent_config: Optional[AgentConfig] = None,
        storage: Optional[IncidentStorage] = None,
        policy_engine: Optional[PolicyEngine] = None,
        remediation_engine: Optional[RemediationEngine] = None,
        verifier: Optional[RecoveryVerifier] = None,
    ) -> None:
        self.config = agent_config or default_config
        self.storage = storage or SQLiteIncidentStorage(self.config.sqlite_db_path)
        self.policy_engine = policy_engine or PolicyEngine()
        self.remediation_engine = remediation_engine or RemediationEngine(self.config)
        self.verifier = verifier or RecoveryVerifier(self.config)

    def diagnose_failure(self, health_result: HealthCheckResult) -> DiagnosisResult:
        """
        Deterministic diagnosis for known failure conditions.
        Architecturally extensible for future AI diagnostic plugins.
        """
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

    def handle_failure(self, health_result: HealthCheckResult) -> Incident:
        """Execute complete self-healing workflow on detected failure."""
        service = "test-app"
        active_incident = self.storage.get_active_incident(service)

        # 1. Create or retrieve active incident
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

        # 2. Check if already escalated
        if incident.status == IncidentStatus.ESCALATED:
            logger.info("Incident %s is already ESCALATED. Awaiting human intervention.", incident.incident_id)
            return incident

        # 3. Diagnosis phase
        incident.transition_to(new_status=IncidentStatus.DIAGNOSING, event_type="diagnosis_started")
        diagnosis = self.diagnose_failure(health_result)
        incident.failure_type = diagnosis.failure_type
        incident.diagnosis = diagnosis.root_cause
        incident.recovery_action = diagnosis.recommended_action
        incident.transition_to(
            new_status=IncidentStatus.DIAGNOSING,
            event_type="diagnosis_completed",
            details=diagnosis.model_dump(),
        )
        self.storage.save_incident(incident)
        logger.info(
            "Incident %s Diagnosed: root_cause=%s, action=%s",
            incident.incident_id,
            diagnosis.root_cause,
            diagnosis.recommended_action.value,
        )

        # 4. Policy Engine Evaluation
        policy_decision = self.policy_engine.evaluate_action(
            action=diagnosis.recommended_action,
            service=service,
            incident=incident,
        )
        if not policy_decision.is_allowed:
            logger.critical("Remediation Rejected by Policy: %s", policy_decision.reason)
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

        # 5. Execute Safe Remediation
        action = diagnosis.recommended_action
        RECOVERY_ATTEMPTS_TOTAL.labels(service=service, action=action.value).inc()

        remediation_result = self.remediation_engine.execute_recovery(incident, action)
        self.storage.save_incident(incident)

        if incident.status == IncidentStatus.ESCALATED:
            RECOVERIES_FAILED_TOTAL.labels(service=service, action=action.value).inc()
            INCIDENTS_ACTIVE.labels(service=service).set(0)
            return incident

        if not remediation_result.success:
            logger.warning("Remediation attempt %d failed for %s", incident.recovery_attempts, incident.incident_id)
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

        # 6. Verification Phase
        verification_result = self.verifier.verify_recovery(incident)
        self.storage.save_incident(incident)

        if verification_result.is_recovered:
            resolution_seconds = max(1.0, time.time() - start_time)
            INCIDENT_RESOLUTION_SECONDS.labels(service=service).observe(resolution_seconds)
            RECOVERIES_SUCCESSFUL_TOTAL.labels(service=service, action=action.value).inc()
            INCIDENTS_ACTIVE.labels(service=service).set(0)
            logger.info("Incident %s successfully RESOLVED in %.1fs.", incident.incident_id, resolution_seconds)
        else:
            logger.warning("Verification failed for incident %s", incident.incident_id)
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
