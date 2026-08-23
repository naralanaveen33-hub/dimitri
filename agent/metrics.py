"""
Dimitri — Self-Healing Server (Phase 7)
Prometheus Self-Healing, Diagnostics, Patching & Sandbox Validation Metrics
"""

from prometheus_client import (
    CONTENT_TYPE_LATEST,
    CollectorRegistry,
    Counter,
    Gauge,
    Histogram,
    generate_latest,
)

AGENT_REGISTRY = CollectorRegistry()

# Phase 4 Operational Metrics
INCIDENTS_TOTAL = Counter(
    "dimitri_incidents_total",
    "Total count of service incidents detected by Dimitri",
    ["service", "failure_type"],
    registry=AGENT_REGISTRY,
)

INCIDENTS_ACTIVE = Gauge(
    "dimitri_incidents_active",
    "Number of currently open/active incidents",
    ["service"],
    registry=AGENT_REGISTRY,
)

RECOVERY_ATTEMPTS_TOTAL = Counter(
    "dimitri_recovery_attempts_total",
    "Total number of remediation attempts executed",
    ["service", "action"],
    registry=AGENT_REGISTRY,
)

RECOVERIES_SUCCESSFUL_TOTAL = Counter(
    "dimitri_recoveries_successful_total",
    "Total number of successful self-healing remediations",
    ["service", "action"],
    registry=AGENT_REGISTRY,
)

RECOVERIES_FAILED_TOTAL = Counter(
    "dimitri_recoveries_failed_total",
    "Total number of failed remediation attempts or escalations",
    ["service", "action"],
    registry=AGENT_REGISTRY,
)

INCIDENT_RESOLUTION_SECONDS = Histogram(
    "dimitri_incident_resolution_seconds",
    "Time taken in seconds from incident detection to resolution",
    ["service"],
    registry=AGENT_REGISTRY,
    buckets=(1.0, 5.0, 10.0, 15.0, 30.0, 60.0, 120.0, 300.0),
)

# Phase 5 Code Error Diagnostics Metrics
CODE_ERRORS_TOTAL = Counter(
    "dimitri_code_errors_total",
    "Total application code exceptions detected",
    ["service", "exception_type"],
    registry=AGENT_REGISTRY,
)

CODE_DIAGNOSES_TOTAL = Counter(
    "dimitri_code_diagnoses_total",
    "Total code defect diagnoses formulated by Dimitri",
    ["service", "confidence_category"],
    registry=AGENT_REGISTRY,
)

CODE_DIAGNOSES_HIGH_CONFIDENCE_TOTAL = Counter(
    "dimitri_code_diagnoses_high_confidence_total",
    "Total high confidence (>= 0.90) code diagnoses completed",
    ["service"],
    registry=AGENT_REGISTRY,
)

CODE_DIAGNOSES_LOW_CONFIDENCE_TOTAL = Counter(
    "dimitri_code_diagnoses_low_confidence_total",
    "Total low confidence (< 0.70 / uncertain) code diagnoses",
    ["service"],
    registry=AGENT_REGISTRY,
)

# Phase 6 AI Patch Generation Metrics
PATCHES_GENERATED_TOTAL = Counter(
    "dimitri_patches_generated_total",
    "Total AI code patches generated",
    ["service"],
    registry=AGENT_REGISTRY,
)

PATCHES_VALIDATED_TOTAL = Counter(
    "dimitri_patches_validated_total",
    "Total AI code patches that passed initial gatekeeper validation",
    ["service"],
    registry=AGENT_REGISTRY,
)

PATCHES_REJECTED_TOTAL = Counter(
    "dimitri_patches_rejected_total",
    "Total AI code patches rejected due to initial validation errors",
    ["service"],
    registry=AGENT_REGISTRY,
)

# Phase 7 Patch Validation & Sandbox Metrics
PATCH_VALIDATION_TOTAL = Counter(
    "dimitri_patch_validation_total",
    "Total candidate patches evaluated through the validation pipeline",
    ["service"],
    registry=AGENT_REGISTRY,
)

PATCH_VALIDATION_SUCCESS_TOTAL = Counter(
    "dimitri_patch_validation_success_total",
    "Total candidate patches accepted after passing all sandbox test stages",
    ["service"],
    registry=AGENT_REGISTRY,
)

PATCH_VALIDATION_FAILURE_TOTAL = Counter(
    "dimitri_patch_validation_failure_total",
    "Total candidate patches rejected during sandbox or test execution",
    ["service", "stage"],
    registry=AGENT_REGISTRY,
)

PATCH_TEST_DURATION_SECONDS = Histogram(
    "dimitri_patch_test_duration_seconds",
    "Time taken to execute complete patch test and sandbox validation pipeline",
    ["service"],
    registry=AGENT_REGISTRY,
    buckets=(1.0, 5.0, 15.0, 30.0, 60.0, 120.0, 300.0),
)

PATCH_SANDBOX_FAILURES_TOTAL = Counter(
    "dimitri_patch_sandbox_failures_total",
    "Total sandbox container boot or runtime health probe failures",
    ["service"],
    registry=AGENT_REGISTRY,
)

PATCH_REGRESSION_FAILURES_TOTAL = Counter(
    "dimitri_patch_regression_failures_total",
    "Total bug fix reproducer or test regression failures",
    ["service"],
    registry=AGENT_REGISTRY,
)

# Phase 8 Staging Deployment & Automatic Rollback Metrics
STAGING_DEPLOYMENTS_TOTAL = Counter(
    "dimitri_staging_deployments_total",
    "Total count of candidate staging deployments initiated",
    ["service"],
    registry=AGENT_REGISTRY,
)

STAGING_DEPLOYMENTS_SUCCESSFUL_TOTAL = Counter(
    "dimitri_staging_deployments_successful_total",
    "Total count of staging deployments successfully validated",
    ["service"],
    registry=AGENT_REGISTRY,
)

STAGING_DEPLOYMENTS_FAILED_TOTAL = Counter(
    "dimitri_staging_deployments_failed_total",
    "Total count of staging deployments that failed validation",
    ["service"],
    registry=AGENT_REGISTRY,
)

STAGING_ROLLBACKS_TOTAL = Counter(
    "dimitri_staging_rollbacks_total",
    "Total count of automatic rollbacks triggered in staging",
    ["service"],
    registry=AGENT_REGISTRY,
)

STAGING_ROLLBACKS_SUCCESSFUL_TOTAL = Counter(
    "dimitri_staging_rollbacks_successful_total",
    "Total count of automatic rollbacks successfully verified in staging",
    ["service"],
    registry=AGENT_REGISTRY,
)

STAGING_ROLLBACKS_FAILED_TOTAL = Counter(
    "dimitri_staging_rollbacks_failed_total",
    "Total count of automatic rollbacks that failed restoration",
    ["service"],
    registry=AGENT_REGISTRY,
)

# Phase 9 Admin Notifications & Autonomy Policy Metrics
NOTIFICATIONS_TOTAL = Counter(
    "dimitri_notifications_total",
    "Total notifications triggered",
    ["service", "event_type"],
    registry=AGENT_REGISTRY,
)

NOTIFICATIONS_SUCCESSFUL_TOTAL = Counter(
    "dimitri_notifications_successful_total",
    "Total notifications successfully delivered or simulated in dry-run",
    ["service"],
    registry=AGENT_REGISTRY,
)

NOTIFICATIONS_FAILED_TOTAL = Counter(
    "dimitri_notifications_failed_total",
    "Total notification dispatch failures",
    ["service"],
    registry=AGENT_REGISTRY,
)

APPROVAL_REQUESTS_TOTAL = Counter(
    "dimitri_approval_requests_total",
    "Total human approval requests generated",
    ["service", "action"],
    registry=AGENT_REGISTRY,
)

APPROVAL_APPROVED_TOTAL = Counter(
    "dimitri_approval_approved_total",
    "Total human approval requests granted",
    ["service", "action"],
    registry=AGENT_REGISTRY,
)

APPROVAL_REJECTED_TOTAL = Counter(
    "dimitri_approval_rejected_total",
    "Total human approval requests rejected",
    ["service", "action"],
    registry=AGENT_REGISTRY,
)

APPROVAL_EXPIRED_TOTAL = Counter(
    "dimitri_approval_expired_total",
    "Total human approval requests expired",
    ["service", "action"],
    registry=AGENT_REGISTRY,
)

AUTONOMY_LEVEL_GAUGE = Gauge(
    "dimitri_autonomy_level",
    "Current configured Dimitri autonomy level (1-5)",
    registry=AGENT_REGISTRY,
)


def get_agent_metrics_exposition() -> bytes:
    """Generate Prometheus exposition format text."""
    return generate_latest(AGENT_REGISTRY)
