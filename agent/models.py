"""
Dimitri — Self-Healing Server (Phase 7)
Data Models & State Machine Definitions
"""

import datetime
from enum import Enum
from typing import Any, Dict, List, Optional
from pydantic import BaseModel, Field


class IncidentSeverity(str, Enum):
    LOW = "LOW"
    MEDIUM = "MEDIUM"
    HIGH = "HIGH"
    CRITICAL = "CRITICAL"


class IncidentStatus(str, Enum):
    DETECTED = "DETECTED"
    DIAGNOSING = "DIAGNOSING"
    EVIDENCE_COLLECTED = "EVIDENCE_COLLECTED"
    DIAGNOSIS_COMPLETE = "DIAGNOSIS_COMPLETE"
    REPAIR_PROPOSED = "REPAIR_PROPOSED"
    WAITING_FOR_REPAIR = "WAITING_FOR_REPAIR"
    PATCH_GENERATING = "PATCH_GENERATING"
    PATCH_VALIDATING = "PATCH_VALIDATING"
    PATCH_PROPOSED = "PATCH_PROPOSED"
    PATCH_TESTING = "PATCH_TESTING"
    PATCH_SANDBOX = "PATCH_SANDBOX"
    PATCH_ACCEPTED = "PATCH_ACCEPTED"
    WAITING_FOR_APPROVAL = "WAITING_FOR_APPROVAL"
    STAGING_DEPLOYMENT = "STAGING_DEPLOYMENT"
    STAGING_VALIDATING = "STAGING_VALIDATING"
    STAGING_VALIDATED = "STAGING_VALIDATED"
    STAGING_FAILED = "STAGING_FAILED"
    CANARY_DEPLOYMENT = "CANARY_DEPLOYMENT"
    CANARY_VALIDATING = "CANARY_VALIDATING"
    CANARY_VALIDATED = "CANARY_VALIDATED"
    CANARY_FAILED = "CANARY_FAILED"
    PRODUCTION_DEPLOYMENT = "PRODUCTION_DEPLOYMENT"
    PRODUCTION_VALIDATING = "PRODUCTION_VALIDATING"
    PRODUCTION_VALIDATED = "PRODUCTION_VALIDATED"
    PRODUCTION_FAILED = "PRODUCTION_FAILED"
    PRODUCTION_ROLLING_BACK = "PRODUCTION_ROLLING_BACK"
    PRODUCTION_ROLLED_BACK = "PRODUCTION_ROLLED_BACK"
    CRITICAL_PRODUCTION_ESCALATION = "CRITICAL_PRODUCTION_ESCALATION"
    ROLLING_BACK = "ROLLING_BACK"
    ROLLED_BACK = "ROLLED_BACK"
    CRITICAL_ESCALATION = "CRITICAL_ESCALATION"
    RECOVERING = "RECOVERING"
    VERIFYING = "VERIFYING"
    RESOLVED = "RESOLVED"
    FAILED = "FAILED"
    ESCALATED = "ESCALATED"


class FailureType(str, Enum):
    APPLICATION_UNHEALTHY = "APPLICATION_UNHEALTHY"
    APPLICATION_CODE_ERROR = "APPLICATION_CODE_ERROR"
    PROCESS_CRASH = "PROCESS_CRASH"
    RESOURCE_EXHAUSTION = "RESOURCE_EXHAUSTION"
    NETWORK_FAILURE = "NETWORK_FAILURE"
    CONFIG_DRIFT = "CONFIG_DRIFT"


class RecoveryAction(str, Enum):
    RESTART_CONTAINER = "restart_container"
    RETRY_HEALTH_CHECK = "retry_health_check"
    PROPOSE_CODE_REPAIR = "propose_code_repair"
    GENERATE_AI_PATCH = "generate_ai_patch"
    VALIDATE_PATCH_IN_SANDBOX = "validate_patch_in_sandbox"
    DEPLOY_TO_STAGING = "deploy_to_staging"
    ROLLBACK_STAGING = "rollback_staging"
    NOOP = "noop"


class AuditEvent(BaseModel):
    """Immutable log entry recorded during incident lifecycle transitions."""
    timestamp: datetime.datetime = Field(
        default_factory=lambda: datetime.datetime.now(datetime.timezone.utc)
    )
    from_status: Optional[IncidentStatus] = None
    to_status: Optional[IncidentStatus] = None
    event_type: str = "status_transition"
    action_taken: Optional[str] = None
    result: Optional[str] = None
    details: Dict[str, Any] = Field(default_factory=dict)


class HealthCheckSnapshot(BaseModel):
    """Snapshot of health state at a given timestamp."""
    timestamp: datetime.datetime = Field(
        default_factory=lambda: datetime.datetime.now(datetime.timezone.utc)
    )
    is_healthy: bool
    status_code: Optional[int] = None
    response_time_ms: float = 0.0
    error_message: Optional[str] = None


class VerificationResult(BaseModel):
    """Verification outcome produced by RecoveryVerifier."""
    timestamp: datetime.datetime = Field(
        default_factory=lambda: datetime.datetime.now(datetime.timezone.utc)
    )
    is_recovered: bool
    status_code: Optional[int] = None
    prometheus_metric_val: Optional[float] = None
    consecutive_successes: int = 0
    message: str = ""


class DiagnosisResult(BaseModel):
    failure_type: FailureType
    root_cause: str
    confidence: float
    recommended_action: RecoveryAction
    details: Dict[str, Any] = Field(default_factory=dict)


class Incident(BaseModel):
    """The central state entity representing a detected system or code failure."""
    incident_id: str
    service: str
    failure_type: FailureType = FailureType.APPLICATION_UNHEALTHY
    severity: IncidentSeverity = IncidentSeverity.HIGH
    status: IncidentStatus = IncidentStatus.DETECTED
    detection_source: str = "health_probe"
    description: str = ""
    error_details: Dict[str, Any] = Field(default_factory=dict)

    # Infrastructure Recovery fields
    diagnosis: Optional[str] = None
    recovery_action: Optional[RecoveryAction] = None
    recovery_attempts: int = 0

    # Phase 5 Code Diagnostics fields
    exception_type: Optional[str] = None
    traceback_str: Optional[str] = None
    source_file: Optional[str] = None
    source_line: Optional[int] = None
    source_function: Optional[str] = None
    confidence: Optional[float] = None
    confidence_category: Optional[str] = None
    risk_level: Optional[str] = None
    proposed_repair: Optional[Dict[str, Any]] = None
    evidence_data: Optional[Dict[str, Any]] = None

    # Phase 6 AI Patching fields
    patch_id: Optional[str] = None
    patch_branch: Optional[str] = None
    patch_diff: Optional[str] = None
    patch_validation_report: Optional[Dict[str, Any]] = None

    # Phase 7 Sandbox & Testing Validation fields
    sandbox_validation_report: Optional[Dict[str, Any]] = None

    # Phase 8 Staging & Rollback fields
    staging_deployment_report: Optional[Dict[str, Any]] = None
    rollback_report: Optional[Dict[str, Any]] = None

    # Phase 9 Autonomy & Approval fields
    approval_id: Optional[str] = None
    notifications_sent: List[str] = Field(default_factory=list)

    # Phase 10 Production & Rollback fields
    production_deployment_report: Optional[Dict[str, Any]] = None
    production_rollback_report: Optional[Dict[str, Any]] = None

    # Lifecycle Timestamps
    created_at: datetime.datetime = Field(
        default_factory=lambda: datetime.datetime.now(datetime.timezone.utc)
    )
    updated_at: datetime.datetime = Field(
        default_factory=lambda: datetime.datetime.now(datetime.timezone.utc)
    )
    resolved_at: Optional[datetime.datetime] = None

    # Audit Trail
    audit_trail: List[AuditEvent] = Field(default_factory=list)

    def transition_to(
        self,
        new_status: IncidentStatus,
        event_type: str,
        action: Optional[str] = None,
        result: Optional[str] = None,
        details: Optional[Dict[str, Any]] = None,
    ) -> None:
        """Atomic state machine transition with audit logging."""
        now = datetime.datetime.now(datetime.timezone.utc)
        audit_event = AuditEvent(
            timestamp=now,
            from_status=self.status,
            to_status=new_status,
            event_type=event_type,
            action_taken=action,
            result=result,
            details=details or {},
        )
        self.audit_trail.append(audit_event)
        self.status = new_status
        self.updated_at = now
        if new_status == IncidentStatus.RESOLVED and not self.resolved_at:
            self.resolved_at = now
