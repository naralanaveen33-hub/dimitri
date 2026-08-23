"""
Dimitri — Self-Healing Server (Phase 4)
Incident & Telemetry Data Models
"""

import datetime
from enum import Enum
from typing import Any, Dict, List, Optional
from pydantic import BaseModel, Field


class IncidentStatus(str, Enum):
    DETECTED = "DETECTED"
    DIAGNOSING = "DIAGNOSING"
    RECOVERING = "RECOVERING"
    VERIFYING = "VERIFYING"
    RESOLVED = "RESOLVED"
    FAILED = "FAILED"
    ESCALATED = "ESCALATED"


class IncidentSeverity(str, Enum):
    LOW = "LOW"
    MEDIUM = "MEDIUM"
    HIGH = "HIGH"
    CRITICAL = "CRITICAL"


class FailureType(str, Enum):
    APPLICATION_UNHEALTHY = "APPLICATION_UNHEALTHY"
    PROCESS_CRASH = "PROCESS_CRASH"
    HTTP_5XX_ERROR = "HTTP_5XX_ERROR"
    HIGH_LATENCY = "HIGH_LATENCY"
    UNKNOWN_FAILURE = "UNKNOWN_FAILURE"


class RecoveryAction(str, Enum):
    RESTART_CONTAINER = "restart_container"
    RETRY_HEALTH_CHECK = "retry_health_check"
    NOOP = "noop"
    ESCALATE_TO_HUMAN = "escalate_to_human"


class AuditEvent(BaseModel):
    timestamp: str = Field(
        default_factory=lambda: datetime.datetime.now(datetime.timezone.utc).isoformat()
    )
    event_type: str
    incident_id: str
    service: str
    action: Optional[str] = None
    attempt: Optional[int] = None
    result: Optional[str] = None
    details: Optional[Dict[str, Any]] = None


class Incident(BaseModel):
    incident_id: str
    created_at: str = Field(
        default_factory=lambda: datetime.datetime.now(datetime.timezone.utc).isoformat()
    )
    updated_at: str = Field(
        default_factory=lambda: datetime.datetime.now(datetime.timezone.utc).isoformat()
    )
    service: str = "test-app"
    failure_type: FailureType = FailureType.APPLICATION_UNHEALTHY
    severity: IncidentSeverity = IncidentSeverity.HIGH
    status: IncidentStatus = IncidentStatus.DETECTED
    detection_source: str = "health_probe"
    description: str = "Service health degradation detected"
    diagnosis: Optional[str] = None
    recovery_action: Optional[RecoveryAction] = None
    recovery_attempts: int = 0
    recovery_result: Optional[str] = None
    resolved_at: Optional[str] = None
    error_details: Optional[Dict[str, Any]] = None
    audit_trail: List[AuditEvent] = Field(default_factory=list)

    def transition_to(
        self,
        new_status: IncidentStatus,
        event_type: str,
        result: Optional[str] = None,
        details: Optional[Dict[str, Any]] = None,
    ) -> AuditEvent:
        """Update status, timestamps, and record an immutable audit event."""
        now = datetime.datetime.now(datetime.timezone.utc).isoformat()
        self.status = new_status
        self.updated_at = now
        if new_status == IncidentStatus.RESOLVED:
            self.resolved_at = now

        event = AuditEvent(
            timestamp=now,
            event_type=event_type,
            incident_id=self.incident_id,
            service=self.service,
            action=self.recovery_action.value if self.recovery_action else None,
            attempt=self.recovery_attempts,
            result=result or new_status.value,
            details=details,
        )
        self.audit_trail.append(event)
        return event


class DiagnosisResult(BaseModel):
    failure_type: FailureType
    root_cause: str
    confidence: float = 1.0
    recommended_action: RecoveryAction
    details: Dict[str, Any] = Field(default_factory=dict)


class VerificationResult(BaseModel):
    is_recovered: bool
    status_code: Optional[int] = None
    prometheus_metric_val: Optional[float] = None
    consecutive_successes: int = 0
    message: str
