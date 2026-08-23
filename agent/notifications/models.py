"""
Dimitri — Self-Healing Server (Phase 9)
Notification Data Models & Event Definitions
"""

import time
from enum import Enum
from typing import Any, Dict, Optional
from pydantic import BaseModel, Field


class NotificationSeverity(str, Enum):
    INFO = "INFO"
    WARNING = "WARNING"
    ERROR = "ERROR"
    CRITICAL = "CRITICAL"


class NotificationEventType(str, Enum):
    INCIDENT_DETECTED = "INCIDENT_DETECTED"
    INFRASTRUCTURE_RECOVERY_STARTED = "INFRASTRUCTURE_RECOVERY_STARTED"
    INFRASTRUCTURE_RECOVERY_SUCCEEDED = "INFRASTRUCTURE_RECOVERY_SUCCEEDED"
    INFRASTRUCTURE_RECOVERY_FAILED = "INFRASTRUCTURE_RECOVERY_FAILED"
    CODE_ERROR_DETECTED = "CODE_ERROR_DETECTED"
    CODE_DIAGNOSIS_COMPLETED = "CODE_DIAGNOSIS_COMPLETED"
    PATCH_GENERATED = "PATCH_GENERATED"
    PATCH_VALIDATION_PASSED = "PATCH_VALIDATION_PASSED"
    PATCH_VALIDATION_FAILED = "PATCH_VALIDATION_FAILED"
    STAGING_DEPLOYED = "STAGING_DEPLOYED"
    STAGING_VALIDATED = "STAGING_VALIDATED"
    STAGING_FAILED = "STAGING_FAILED"
    STAGING_ROLLBACK_STARTED = "STAGING_ROLLBACK_STARTED"
    STAGING_ROLLBACK_SUCCEEDED = "STAGING_ROLLBACK_SUCCEEDED"
    STAGING_ROLLBACK_FAILED = "STAGING_ROLLBACK_FAILED"
    APPROVAL_REQUIRED = "APPROVAL_REQUIRED"
    APPROVAL_GRANTED = "APPROVAL_GRANTED"
    APPROVAL_REJECTED = "APPROVAL_REJECTED"
    CRITICAL_ESCALATION = "CRITICAL_ESCALATION"


class NotificationDeliveryStatus(str, Enum):
    PENDING = "PENDING"
    SENT = "SENT"
    DRY_RUN = "DRY_RUN"
    FAILED = "FAILED"
    THROTTLED = "THROTTLED"


class NotificationRecord(BaseModel):
    """Audit record for a notification dispatch."""
    notification_id: str
    incident_id: str
    event_type: NotificationEventType
    severity: NotificationSeverity
    recipient: str
    subject: str
    body: str
    status: NotificationDeliveryStatus = NotificationDeliveryStatus.PENDING
    attempt_count: int = 0
    created_at: float = Field(default_factory=time.time)
    sent_at: Optional[float] = None
    error_message: Optional[str] = None
    metadata: Dict[str, Any] = Field(default_factory=dict)

    def to_dict(self) -> Dict[str, Any]:
        return self.model_dump()
