"""
Dimitri — Self-Healing Server (Phase 4)
Prometheus Self-Healing Metrics Registry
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


def get_agent_metrics_exposition() -> bytes:
    """Generate Prometheus exposition format text."""
    return generate_latest(AGENT_REGISTRY)
