"""
Dimitri — Self-Healing Server (Phase 13)
Notification Data Models & Incident Communication Story Schema
"""

import time
from enum import Enum
from typing import Any, Dict, List, Optional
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
    # Phase 10 Production Lifecycle Events
    PRODUCTION_DEPLOYMENT_REQUESTED = "PRODUCTION_DEPLOYMENT_REQUESTED"
    PRODUCTION_CANARY_STARTED = "PRODUCTION_CANARY_STARTED"
    PRODUCTION_CANARY_VALIDATED = "PRODUCTION_CANARY_VALIDATED"
    PRODUCTION_CANARY_FAILED = "PRODUCTION_CANARY_FAILED"
    PRODUCTION_DEPLOYMENT_STARTED = "PRODUCTION_DEPLOYMENT_STARTED"
    PRODUCTION_DEPLOYMENT_SUCCEEDED = "PRODUCTION_DEPLOYMENT_SUCCEEDED"
    PRODUCTION_DEPLOYMENT_FAILED = "PRODUCTION_DEPLOYMENT_FAILED"
    PRODUCTION_ROLLBACK_STARTED = "PRODUCTION_ROLLBACK_STARTED"
    PRODUCTION_ROLLBACK_SUCCEEDED = "PRODUCTION_ROLLBACK_SUCCEEDED"
    PRODUCTION_ROLLBACK_FAILED = "PRODUCTION_ROLLBACK_FAILED"
    CRITICAL_PRODUCTION_ESCALATION = "CRITICAL_PRODUCTION_ESCALATION"


class StatusBadgeColor(str, Enum):
    GREEN = "GREEN"
    YELLOW = "YELLOW"
    ORANGE = "ORANGE"
    RED = "RED"
    CRITICAL = "CRITICAL"


class TimelineEvent(BaseModel):
    """Single milestone in the incident lifecycle timeline."""
    timestamp_str: str
    label: str
    status: str = "COMPLETED"
    is_active: bool = False


class ChangeSummary(BaseModel):
    """Explicit declaration of before, change, and after states."""
    change_type: str = "INFRASTRUCTURE"  # INFRASTRUCTURE, CODE_REPAIR, STAGING, PRODUCTION, ROLLBACK
    before_state: str
    change_applied: str
    after_state: str
    is_production_change: bool = False
    production_impact_note: str = "NO PRODUCTION CHANGE"


class ActionButton(BaseModel):
    """Configurable call-to-action button in the email."""
    label: str
    url: str
    is_primary: bool = False


class IncidentStory(BaseModel):
    """
    Comprehensive, dual-level Incident Communication Story.
    Answers all 7 core questions at the top in simple language,
    followed by the technical and forensic breakdown below.
    """
    # Header & Meta
    application_name: str = "Dimitri Application"
    environment: str = "Production"
    incident_id: str
    timestamp_str: str = Field(default_factory=lambda: time.strftime("%Y-%m-%d %H:%M:%S UTC", time.gmtime()))
    severity: NotificationSeverity = NotificationSeverity.INFO
    event_type: NotificationEventType = NotificationEventType.INCIDENT_DETECTED
    badge_label: str = "RESOLVED"
    badge_color: StatusBadgeColor = StatusBadgeColor.GREEN
    incident_title: str = "Your application is healthy again"

    # Human / Admin Summary (The 7 Core Questions in Order)
    what_happened: str
    why_it_happened: str
    what_was_affected: str
    what_changed: str
    dimitri_actions: List[str] = Field(default_factory=list)
    current_state: str
    action_required: str = "No action is currently required. Dimitri will continue monitoring the application."
    is_action_required: bool = False

    # Visual Elements & Change Matrix
    timeline: List[TimelineEvent] = Field(default_factory=list)
    change_summary: Optional[ChangeSummary] = None
    actions_completed: List[str] = Field(default_factory=list)
    action_buttons: List[ActionButton] = Field(default_factory=list)

    # Technical & Forensic Details
    detection_method: Optional[str] = None
    service_name: str = "test-app"
    exception_type: Optional[str] = None
    exception_message: Optional[str] = None
    http_method: Optional[str] = None
    http_endpoint: Optional[str] = None
    http_status_code: Optional[int] = None
    source_file: Optional[str] = None
    source_line: Optional[int] = None
    source_function: Optional[str] = None
    observed_facts: Optional[str] = None
    dimitri_inference: Optional[str] = None
    confidence_score: Optional[float] = None
    confidence_category: Optional[str] = None
    root_cause_analysis: Optional[str] = None

    # Infrastructure Recovery Telemetry
    recovery_action: Optional[str] = None
    recovery_attempts: Optional[int] = None
    recovery_duration_seconds: Optional[float] = None
    health_probe_results: Optional[str] = None
    stability_window: Optional[str] = None

    # Container & Host Identifiers
    container_name: Optional[str] = None
    container_id: Optional[str] = None
    docker_image: Optional[str] = None
    image_digest: Optional[str] = None
    git_branch: Optional[str] = None
    git_commit: Optional[str] = None

    # Patch & Deployment Telemetry
    patch_id: Optional[str] = None
    approval_id: Optional[str] = None
    deployment_id: Optional[str] = None
    rollback_id: Optional[str] = None
    patch_explanation: Optional[str] = None
    patch_diff: Optional[str] = None
    patch_before_snippet: Optional[str] = None
    patch_after_snippet: Optional[str] = None

    # Forensic Logs & Traces
    sanitized_stack_trace: Optional[str] = None
    application_logs: Optional[str] = None
    additional_details: Dict[str, Any] = Field(default_factory=dict)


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
    html_body: Optional[str] = None
    story: Optional[IncidentStory] = None
    status: NotificationDeliveryStatus = NotificationDeliveryStatus.PENDING
    attempt_count: int = 0
    created_at: float = Field(default_factory=time.time)
    sent_at: Optional[float] = None
    error_message: Optional[str] = None
    metadata: Dict[str, Any] = Field(default_factory=dict)

    def to_dict(self) -> Dict[str, Any]:
        return self.model_dump()
