"""
Dimitri — Self-Healing Server (Phase 7)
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
    target_service_name: str = Field(
        default_factory=lambda: os.getenv("DIMITRI_TARGET_SERVICE_NAME", "test-app")
    )

    # Remediation & Diagnostics
    app_source_root: str = Field(
        default_factory=lambda: os.getenv(
            "DIMITRI_APP_SOURCE_ROOT",
            "/app_source" if os.path.exists("/app_source") else os.path.abspath(
                os.path.join(os.path.dirname(__file__), "..", "app")
            )
        )
    )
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

    # Phase 9: Autonomy Policy, Approvals & Notifications
    autonomy_level: int = Field(
        default_factory=lambda: int(os.getenv("DIMITRI_AUTONOMY_LEVEL", "2"))
    )
    notification_dry_run: bool = Field(
        default_factory=lambda: os.getenv("NOTIFICATION_DRY_RUN", "true").lower() in ("true", "1", "yes")
    )
    smtp_host: str = Field(
        default_factory=lambda: os.getenv("SMTP_HOST", "localhost")
    )
    smtp_port: int = Field(
        default_factory=lambda: int(os.getenv("SMTP_PORT", "587"))
    )
    smtp_username: str = Field(
        default_factory=lambda: os.getenv("SMTP_USERNAME", "")
    )
    smtp_password: str = Field(
        default_factory=lambda: os.getenv("SMTP_PASSWORD", "")
    )
    smtp_from: str = Field(
        default_factory=lambda: os.getenv("SMTP_FROM", "dimitri-alerts@localhost")
    )
    admin_email: str = Field(
        default_factory=lambda: os.getenv("ADMIN_EMAIL", "admin@localhost")
    )
    approval_timeout_seconds: float = Field(
        default_factory=lambda: float(os.getenv("DIMITRI_APPROVAL_TIMEOUT_SECONDS", "3600.0"))
    )
    approval_secret_key: str = Field(
        default_factory=lambda: os.getenv("DIMITRI_APPROVAL_SECRET_KEY", "dimitri-secret-approval-key")
    )
    # Phase 10: Controlled Production Deployment, Canary & Rollback
    production_deployment_enabled: bool = Field(
        default_factory=lambda: os.getenv("DIMITRI_PRODUCTION_DEPLOYMENT_ENABLED", "false").lower() in ("true", "1", "yes")
    )
    production_requires_approval: bool = Field(
        default_factory=lambda: os.getenv("PRODUCTION_DEPLOYMENT_REQUIRES_APPROVAL", "true").lower() in ("true", "1", "yes")
    )
    canary_monitoring_period_seconds: float = Field(
        default_factory=lambda: float(os.getenv("DIMITRI_CANARY_MONITORING_PERIOD_SECONDS", "60.0"))
    )
    production_monitoring_period_seconds: float = Field(
        default_factory=lambda: float(os.getenv("DIMITRI_PRODUCTION_MONITORING_PERIOD_SECONDS", "300.0"))
    )
    production_canary_port: int = Field(
        default_factory=lambda: int(os.getenv("DIMITRI_CANARY_PORT", "8101"))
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
