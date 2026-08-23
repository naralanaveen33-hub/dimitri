"""
Dimitri — Self-Healing Server (Phase 10)
Production Deployment Data Models & Schemas
"""

import time
from enum import Enum
from typing import Any, Dict, List, Optional
from pydantic import BaseModel, Field


class ProductionDeploymentStage(str, Enum):
    REQUESTED = "REQUESTED"
    POLICY_CHECK = "POLICY_CHECK"
    APPROVAL_CHECK = "APPROVAL_CHECK"
    SNAPSHOT_RECORDED = "SNAPSHOT_RECORDED"
    CANARY_STARTING = "CANARY_STARTING"
    CANARY_HEALTH_CHECK = "CANARY_HEALTH_CHECK"
    CANARY_MONITORING = "CANARY_MONITORING"
    CANARY_VALIDATED = "CANARY_VALIDATED"
    CANARY_FAILED = "CANARY_FAILED"
    PRODUCTION_ROLLOUT = "PRODUCTION_ROLLOUT"
    POST_DEPLOYMENT_MONITORING = "POST_DEPLOYMENT_MONITORING"
    PRODUCTION_VALIDATED = "PRODUCTION_VALIDATED"
    PRODUCTION_FAILED = "PRODUCTION_FAILED"
    ROLLING_BACK = "ROLLING_BACK"
    ROLLBACK_SUCCESS = "ROLLBACK_SUCCESS"
    CRITICAL_ESCALATION = "CRITICAL_ESCALATION"


class ProductionDeploymentVerdict(str, Enum):
    PENDING = "PENDING"
    CANARY_VALIDATED = "CANARY_VALIDATED"
    CANARY_FAILED = "CANARY_FAILED"
    PRODUCTION_VALIDATED = "PRODUCTION_VALIDATED"
    PRODUCTION_FAILED = "PRODUCTION_FAILED"
    ROLLBACK_SUCCESS = "ROLLBACK_SUCCESS"
    CRITICAL_ESCALATION = "CRITICAL_ESCALATION"
    REJECTED = "REJECTED"


class PreDeploymentSnapshot(BaseModel):
    """Immutable snapshot of the known-good production environment before any modification."""
    snapshot_id: str
    incident_id: str
    approval_id: str
    container_id: str
    container_name: str
    image_tag: str
    image_digest: str
    git_commit: str
    created_at: float = Field(default_factory=time.time)
    metadata: Dict[str, Any] = Field(default_factory=dict)


class CanaryReport(BaseModel):
    """Execution telemetry and stability report for the canary candidate container."""
    canary_container_id: Optional[str] = None
    canary_container_name: str
    canary_port: int
    image_digest: str
    health_check_status: str
    error_rate: float = 0.0
    restart_count: int = 0
    duration_seconds: float = 0.0
    verdict: ProductionDeploymentVerdict
    failure_reasons: List[str] = Field(default_factory=list)
    created_at: float = Field(default_factory=time.time)


class ProductionRollbackReport(BaseModel):
    """Audit report for an automated production rollback operation."""
    rollback_id: str
    incident_id: str
    failed_image_digest: str
    restored_image_digest: str
    restored_container_id: Optional[str] = None
    rollback_status: ProductionDeploymentVerdict
    rollback_trigger_reason: str
    health_verified: bool
    duration_seconds: float
    created_at: float = Field(default_factory=time.time)


class ProductionDeploymentReport(BaseModel):
    """Comprehensive, append-only production deployment audit record."""
    deployment_id: str
    incident_id: str
    approval_id: str
    repair_commit: str
    candidate_image_digest: str
    current_stage: ProductionDeploymentStage = ProductionDeploymentStage.REQUESTED
    verdict: ProductionDeploymentVerdict = ProductionDeploymentVerdict.PENDING
    pre_snapshot: Optional[PreDeploymentSnapshot] = None
    canary_report: Optional[CanaryReport] = None
    rollback_report: Optional[ProductionRollbackReport] = None
    post_monitoring_status: str = "PENDING"
    failure_reasons: List[str] = Field(default_factory=list)
    started_at: float = Field(default_factory=time.time)
    completed_at: Optional[float] = None
    duration_seconds: float = 0.0
    metadata: Dict[str, Any] = Field(default_factory=dict)

    def to_dict(self) -> Dict[str, Any]:
        return self.model_dump()


class ProductionConfig(BaseModel):
    """Production deployment operational parameters."""
    container_name: str = "dimitri-test-app"
    host_port: int = 8000
    host_ip: str = "127.0.0.1"
    canary_container_name: str = "dimitri-production-canary"
    canary_port: int = 8101
    cpu_limit: str = "1.0"
    memory_limit: str = "512m"
    pids_limit: int = 100
    canary_monitoring_period_seconds: float = 60.0
    production_monitoring_period_seconds: float = 300.0
    max_error_rate: float = 0.05
    max_restarts: int = 0
    max_rollback_attempts: int = 1
