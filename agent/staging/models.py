"""
Dimitri — Self-Healing Server (Phase 8)
Staging Deployment & Automatic Rollback Data Models
"""

import time
from enum import Enum
from typing import Any, Dict, List, Optional
from pydantic import BaseModel, Field


class DeploymentStage(str, Enum):
    STAGING_DEPLOYMENT_REQUESTED = "STAGING_DEPLOYMENT_REQUESTED"
    BUILDING = "BUILDING"
    BUILT = "BUILT"
    STAGING_DEPLOYING = "STAGING_DEPLOYING"
    STAGING_HEALTH_CHECK = "STAGING_HEALTH_CHECK"
    STAGING_TESTING = "STAGING_TESTING"
    STAGING_MONITORING = "STAGING_MONITORING"
    STAGING_VALIDATED = "STAGING_VALIDATED"
    STAGING_FAILED = "STAGING_FAILED"
    ROLLBACK_REQUESTED = "ROLLBACK_REQUESTED"
    ROLLING_BACK = "ROLLING_BACK"
    ROLLBACK_VERIFYING = "ROLLBACK_VERIFYING"
    ROLLBACK_SUCCESS = "ROLLBACK_SUCCESS"
    ROLLBACK_FAILED = "ROLLBACK_FAILED"
    CRITICAL_ESCALATION = "CRITICAL_ESCALATION"


class DeploymentVerdict(str, Enum):
    STAGING_VALIDATED = "STAGING_VALIDATED"
    STAGING_FAILED = "STAGING_FAILED"
    ROLLBACK_SUCCESS = "ROLLBACK_SUCCESS"
    ROLLBACK_FAILED = "ROLLBACK_FAILED"


class StageExecutionStatus(str, Enum):
    PASS = "PASS"
    FAIL = "FAIL"
    SKIPPED = "SKIPPED"
    TIMEOUT = "TIMEOUT"


class DeploymentStageResult(BaseModel):
    stage_name: str
    status: StageExecutionStatus
    duration_seconds: float = 0.0
    message: str = ""
    details: Dict[str, Any] = Field(default_factory=dict)


class ImageMetadata(BaseModel):
    """Immutable image identifier metadata."""
    image_tag: str
    image_id: Optional[str] = None
    git_commit: str
    incident_id: str
    build_timestamp: float = Field(default_factory=time.time)
    is_known_good: bool = False


class RollbackReport(BaseModel):
    """Audit dossier for an automatic rollback event."""
    incident_id: str
    candidate_image: str
    restored_image: str
    rollback_trigger_reason: str
    rollback_status: DeploymentVerdict
    health_verified: bool = False
    regression_verified: bool = False
    duration_seconds: float = 0.0
    container_id: Optional[str] = None
    stage_results: List[DeploymentStageResult] = Field(default_factory=list)
    timestamp: float = Field(default_factory=time.time)

    def to_dict(self) -> Dict[str, Any]:
        return self.model_dump()


class StagingDeploymentReport(BaseModel):
    """Audit dossier for a staging deployment lifecycle."""
    incident_id: str
    candidate_image: ImageMetadata
    previous_known_good_image: ImageMetadata
    verdict: DeploymentVerdict
    current_stage: DeploymentStage
    duration_seconds: float = 0.0
    staging_port: int = 8100
    staging_container_name: str = "dimitri-staging-app"
    staging_container_id: Optional[str] = None
    health_check_status: StageExecutionStatus = StageExecutionStatus.SKIPPED
    regression_test_status: StageExecutionStatus = StageExecutionStatus.SKIPPED
    monitoring_status: StageExecutionStatus = StageExecutionStatus.SKIPPED
    failure_reasons: List[str] = Field(default_factory=list)
    stage_results: List[DeploymentStageResult] = Field(default_factory=list)
    rollback_report: Optional[RollbackReport] = None
    timestamp: float = Field(default_factory=time.time)

    def add_stage_result(self, stage: DeploymentStageResult) -> None:
        self.stage_results.append(stage)
        if stage.status in (StageExecutionStatus.FAIL, StageExecutionStatus.TIMEOUT):
            self.failure_reasons.append(f"{stage.stage_name}: {stage.message}")

    def to_dict(self) -> Dict[str, Any]:
        return self.model_dump()


class DeploymentTargetConfig(BaseModel):
    """Configuration for the isolated staging environment."""
    container_name: str = "dimitri-staging-app"
    port: int = 8100
    host: str = "127.0.0.1"
    cpu_limit: str = "1.0"
    memory_limit: str = "512m"
    pids_limit: int = 100
    health_timeout_seconds: float = 30.0
    test_timeout_seconds: float = 60.0
    monitoring_period_seconds: float = 10.0  # Configurable stability window
    http_5xx_threshold_rate: float = 0.05
    max_restarts_allowed: int = 0
