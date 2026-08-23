"""
Dimitri — Self-Healing Server (Phase 7)
Patch Testing & Sandbox Validation Data Models
"""

from enum import Enum
import time
from typing import Any, Dict, List, Optional
from pydantic import BaseModel, Field


class ValidationVerdict(str, Enum):
    PATCH_ACCEPTED = "PATCH_ACCEPTED"
    PATCH_REJECTED = "PATCH_REJECTED"


class StageStatus(str, Enum):
    PASS = "PASS"
    FAIL = "FAIL"
    SKIPPED = "SKIPPED"
    TIMEOUT = "TIMEOUT"


class StageResult(BaseModel):
    """Detailed outcome of an individual validation stage."""
    stage_name: str
    status: StageStatus
    duration_seconds: float = 0.0
    message: str = ""
    details: Dict[str, Any] = Field(default_factory=dict)


class BaselineSnapshot(BaseModel):
    """Snapshot of system and test suite state prior to patch execution."""
    git_commit: str = "HEAD"
    app_version: str = "0.1.0"
    unit_test_count: int = 0
    health_status: str = "OPERATIONAL"
    captured_at: float = Field(default_factory=time.time)


class PatchValidationReport(BaseModel):
    """Structured, execution-verified audit report comparing baseline vs patched application."""
    incident_id: str
    patch_id: str
    patch_branch: str
    patch_commit: str
    baseline_commit: str
    baseline_snapshot: Optional[BaselineSnapshot] = None

    # Granular stage statuses
    static_validation: StageStatus = StageStatus.SKIPPED
    unit_tests: StageStatus = StageStatus.SKIPPED
    integration_tests: StageStatus = StageStatus.SKIPPED
    bug_fix_verification: StageStatus = StageStatus.SKIPPED
    docker_build: StageStatus = StageStatus.SKIPPED
    sandbox_health: StageStatus = StageStatus.SKIPPED
    regression_tests: StageStatus = StageStatus.SKIPPED
    security_scan: StageStatus = StageStatus.SKIPPED

    stage_results: List[StageResult] = Field(default_factory=list)
    result: ValidationVerdict = ValidationVerdict.PATCH_REJECTED
    failure_reasons: List[str] = Field(default_factory=list)
    cleanup_performed: bool = True
    timestamp: float = Field(default_factory=time.time)

    def add_stage_result(self, stage: StageResult) -> None:
        self.stage_results.append(stage)
        if stage.status in (StageStatus.FAIL, StageStatus.TIMEOUT):
            self.failure_reasons.append(f"{stage.stage_name}: {stage.message}")

    def to_dict(self) -> Dict[str, Any]:
        return self.model_dump()
