"""
Dimitri — Self-Healing Server (Phase 9)
Human-in-the-Loop Approval Data Models
"""

import time
from enum import Enum
from typing import Any, Dict, Optional
from pydantic import BaseModel, Field


class ApprovalStatus(str, Enum):
    PENDING = "PENDING"
    APPROVED = "APPROVED"
    REJECTED = "REJECTED"
    EXPIRED = "EXPIRED"


class ApprovalRecord(BaseModel):
    """Immutable audit record for an operation requiring human authorization."""
    approval_id: str
    incident_id: str
    requested_action: str
    required_level: int
    current_level: int
    status: ApprovalStatus = ApprovalStatus.PENDING
    approver: Optional[str] = None
    decision_reason: Optional[str] = None
    approval_token: str
    created_at: float = Field(default_factory=time.time)
    expires_at: float
    decision_at: Optional[float] = None
    metadata: Dict[str, Any] = Field(default_factory=dict)

    def is_expired(self, current_time: Optional[float] = None) -> bool:
        now = current_time or time.time()
        return now > self.expires_at

    def to_dict(self) -> Dict[str, Any]:
        return self.model_dump()
