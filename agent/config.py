"""
Dimitri — Self-Healing Server (Phase 4)
Agent Configuration
"""

import os
from pydantic import BaseModel, Field


class AgentConfig(BaseModel):
    # Polling & Detection
    poll_interval_seconds: float = Field(
        default_factory=lambda: float(os.getenv("DIMITRI_POLL_INTERVAL", "5.0"))
    )
    test_app_url: str = Field(
        default_factory=lambda: os.getenv("DIMITRI_TEST_APP_URL", "http://test-app:8000")
    )
    prometheus_url: str = Field(
        default_factory=lambda: os.getenv("DIMITRI_PROMETHEUS_URL", "http://prometheus:9090")
    )
    recovery_helper_url: str = Field(
        default_factory=lambda: os.getenv("DIMITRI_RECOVERY_HELPER_URL", "http://recovery-helper:8080")
    )

    # Remediation Limits
    max_recovery_attempts: int = Field(
        default_factory=lambda: int(os.getenv("DIMITRI_MAX_RECOVERY_ATTEMPTS", "3"))
    )
    cooldown_seconds: float = Field(
        default_factory=lambda: float(os.getenv("DIMITRI_COOLDOWN_SECONDS", "10.0"))
    )
    stability_period_seconds: float = Field(
        default_factory=lambda: float(os.getenv("DIMITRI_STABILITY_PERIOD_SECONDS", "10.0"))
    )

    # Storage & Persistence
    sqlite_db_path: str = Field(
        default_factory=lambda: os.getenv("DIMITRI_SQLITE_DB_PATH", "./data/incidents.db")
    )

    # Telemetry
    metrics_port: int = Field(
        default_factory=lambda: int(os.getenv("DIMITRI_AGENT_METRICS_PORT", "8001"))
    )
    log_level: str = Field(
        default_factory=lambda: os.getenv("LOG_LEVEL", "INFO").upper()
    )


# Singleton default config instance
config = AgentConfig()
