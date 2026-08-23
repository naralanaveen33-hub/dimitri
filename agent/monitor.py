"""
Dimitri — Self-Healing Server (Phase 4)
Health Monitor & Failure Detection Engine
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
    details: Dict[str, Any] = {}


class HealthMonitor:
    """Monitors service endpoints and Prometheus metrics for failure signals."""

    def __init__(
        self,
        agent_config: Optional[AgentConfig] = None,
        http_client: Optional[httpx.Client] = None,
    ) -> None:
        self.config = agent_config or default_config
        self.client = http_client or httpx.Client(timeout=4.0)

    def check_health(self) -> HealthCheckResult:
        """
        Execute dual-layer health detection:
        1. HTTP Probe to /health
        2. Prometheus Metric Probe (dimitri_app_health_status)
        """
        app_url = f"{self.config.test_app_url.rstrip('/')}/health"
        prom_url = f"{self.config.prometheus_url.rstrip('/')}/api/v1/query"

        # 1. Primary Direct Health Probe
        try:
            resp = self.client.get(app_url)
            if resp.status_code == 200:
                return HealthCheckResult(
                    is_healthy=True,
                    status_code=200,
                    detection_source="http_probe",
                    details=resp.json() if resp.headers.get("content-type", "").startswith("application/json") else {},
                )
            else:
                # 503 or error status code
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
                    details=data,
                )
        except Exception as exc:
            logger.warning("Connection failure to target application: %s", exc)
            return HealthCheckResult(
                is_healthy=False,
                status_code=None,
                failure_reason=f"Connection refused / timeout: {exc}",
                detection_source="connection_failure",
                details={"error": str(exc)},
            )

    def check_prometheus_metric(self) -> Optional[float]:
        """Query Prometheus for dimitri_app_health_status metric value."""
        prom_url = f"{self.config.prometheus_url.rstrip('/')}/api/v1/query"
        try:
            resp = self.client.get(
                prom_url,
                params={"query": "dimitri_app_health_status"},
            )
            if resp.status_code == 200:
                data = resp.json()
                results = data.get("data", {}).get("result", [])
                if results:
                    return float(results[0].get("value", [0, 0])[1])
        except Exception as err:
            logger.debug("Prometheus metric query error: %s", err)
        return None
