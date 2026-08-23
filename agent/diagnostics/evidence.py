"""
Dimitri — Self-Healing Server (Phase 5)
Forensic Error Evidence Collection & Aggregation
"""

import time
from typing import Any, Dict, List, Optional
from pydantic import BaseModel, Field


class ErrorEvidence(BaseModel):
    """Forensic evidence dossier aggregated from a failed application."""
    incident_id: str
    timestamp: float = Field(default_factory=time.time)
    service: str
    exception_type: str
    exception_message: str
    raw_traceback: str
    app_version: str = "unknown"
    container_id: Optional[str] = None
    endpoint: Optional[str] = None
    method: Optional[str] = None
    recent_logs: List[str] = Field(default_factory=list)
    health_state: Dict[str, Any] = Field(default_factory=dict)
    prometheus_metrics: Dict[str, Any] = Field(default_factory=dict)

    def to_summary_dict(self) -> Dict[str, Any]:
        """Produce clean dictionary without excessive blob strings."""
        return {
            "incident_id": self.incident_id,
            "timestamp": self.timestamp,
            "service": self.service,
            "exception_type": self.exception_type,
            "exception_message": self.exception_message,
            "app_version": self.app_version,
            "endpoint": self.endpoint,
            "method": self.method,
            "has_traceback": bool(self.raw_traceback),
            "recent_logs_count": len(self.recent_logs),
        }
