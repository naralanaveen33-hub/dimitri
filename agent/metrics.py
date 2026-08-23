"""
Dimitri — Self-Healing Server (Phase 6)
Prometheus Self-Healing, Code Diagnostics & Patching Metrics Registry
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
    "Total AI code patches that passed all security and syntax validations",
    ["service"],
    registry=AGENT_REGISTRY,
)

PATCHES_REJECTED_TOTAL = Counter(
    "dimitri_patches_rejected_total",
    "Total AI code patches rejected due to validation or security errors",
    ["service"],
    registry=AGENT_REGISTRY,
)


def get_agent_metrics_exposition() -> bytes:
    """Generate Prometheus exposition format text."""
    return generate_latest(AGENT_REGISTRY)
