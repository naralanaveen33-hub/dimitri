"""
Dimitri — Self-Healing Server (Phase 5)
Health Monitor & Dual Anomaly / Code Error Detection Engine
"""

import logging
from typing import Any, Dict, Optional
import httpx
from pydantic import BaseModel

from config import AgentConfig, config as default_config

logger = logging.getLogger("dimitri.monitor")


class HealthCheckResult(BaseModel):
    is_healthy: bool
    status_code: Optional[int] = None
    failure_reason: Optional[str] = None
    detection_source: str = "health_probe"
    is_code_error: bool = False
    error_payload: Optional[Dict[str, Any]] = None
    details: Dict[str, Any] = {}


class HealthMonitor:
    """Monitors service endpoints, error telemetry buffers, and Prometheus metrics."""

    def __init__(
        self,
        agent_config: Optional[AgentConfig] = None,
        http_client: Optional[httpx.Client] = None,
    ) -> None:
        self.config = agent_config or default_config
        self.client = http_client or httpx.Client(timeout=4.0)
        self.last_seen_error_timestamp: float = 0.0

    def check_health(self) -> HealthCheckResult:
        """
        Execute multi-layer detection:
        1. Check application error telemetry buffer for new unhandled exceptions.
        2. Probe /health for service degradation (503).
        """
        app_base = self.config.test_app_url.rstrip("/")
        error_buf_url = f"{app_base}/test/errors/last"
        health_url = f"{app_base}/health"

        # 1. Probe Application Error Buffer for Code Errors
        try:
            err_resp = self.client.get(error_buf_url)
            if err_resp.status_code == 200:
                data = err_resp.json()
                if data.get("has_error") and data.get("error"):
                    err_info = data["error"]
                    err_ts = float(err_info.get("timestamp", 0.0))
                    if err_ts > self.last_seen_error_timestamp:
                        self.last_seen_error_timestamp = err_ts
                        exc_type = err_info.get("exception_type", "UnknownError")
                        exc_msg = err_info.get("message", "")
                        logger.warning(
                            "Application Code Error intercepted: %s - %s",
                            exc_type,
                            exc_msg,
                        )
                        return HealthCheckResult(
                            is_healthy=False,
                            status_code=500,
                            failure_reason=f"Application Exception: {exc_type} - {exc_msg}",
                            detection_source="application_error_buffer",
                            is_code_error=True,
                            error_payload=err_info,
                            details=err_info,
                        )
        except Exception as exc:
            logger.debug("Error buffer probe error (non-fatal): %s", exc)

        # 2. Standard Infrastructure / Health Probe
        try:
            resp = self.client.get(health_url)
            if resp.status_code == 200:
                return HealthCheckResult(
                    is_healthy=True,
                    status_code=200,
                    detection_source="http_probe",
                    details=resp.json() if resp.headers.get("content-type", "").startswith("application/json") else {},
                )
            else:
                data = {}
                try:
                    data = resp.json()
                except Exception:
                    pass
                reason = data.get("reason", f"HTTP {resp.status_code} returned by /health")
                logger.warning("Failure detected by HTTP probe: %s", reason)
                return HealthCheckResult(
                    is_healthy=False,
                    status_code=resp.status_code,
                    failure_reason=reason,
                    detection_source="http_probe",
                    is_code_error=False,
                    details=data,
                )
        except Exception as exc:
            logger.warning("Connection failure to target application: %s", exc)
            return HealthCheckResult(
                is_healthy=False,
                status_code=None,
                failure_reason=f"Connection refused / timeout: {exc}",
                detection_source="connection_failure",
                is_code_error=False,
                details={"error": str(exc)},
            )
