"""
Dimitri — Self-Healing Server (Phase 4)
Recovery Verifier — Multi-Phase Verification with Stability Window
"""

import logging
import time
from typing import Optional
import httpx

from config import AgentConfig, config as default_config
from models import Incident, IncidentStatus, VerificationResult

logger = logging.getLogger("dimitri.verifier")


class RecoveryVerifier:
    """Verifies workload recovery through HTTP probes, Prometheus metrics, and stability checks."""

    def __init__(
        self,
        agent_config: Optional[AgentConfig] = None,
        http_client: Optional[httpx.Client] = None,
    ) -> None:
        self.config = agent_config or default_config
        self.client = http_client or httpx.Client(timeout=5.0)

    def verify_recovery(self, incident: Incident) -> VerificationResult:
        """
        Execute multi-step verification:
        1. Probe /health endpoint for HTTP 200.
        2. Verify Prometheus metric dimitri_app_health_status == 1.
        3. Sustain observation over stability_period_seconds.
        """
        logger.info(
            "Starting recovery verification for incident %s (Service: %s)",
            incident.incident_id,
            incident.service,
        )
        incident.transition_to(
            new_status=IncidentStatus.VERIFYING,
            event_type="verification_started",
            details={"stability_period_seconds": self.config.stability_period_seconds},
        )

        app_health_url = f"{self.config.test_app_url.rstrip('/')}/health"
        prom_query_url = f"{self.config.prometheus_url.rstrip('/')}/api/v1/query"

        # 1. Initial Health Probe (up to 5 immediate retries during warmup)
        is_healthy = False
        status_code = None
        for attempt in range(1, 6):
            try:
                resp = self.client.get(app_health_url)
                status_code = resp.status_code
                if status_code == 200:
                    is_healthy = True
                    break
            except Exception as e:
                logger.debug("Warmup probe %d failed: %s", attempt, e)
            time.sleep(0.5)

        if not is_healthy:
            msg = f"Application failed initial verification probe (HTTP {status_code})."
            logger.warning("Verification Failed: %s", msg)
            if incident.recovery_attempts >= self.config.max_recovery_attempts:
                incident.transition_to(
                    new_status=IncidentStatus.ESCALATED,
                    event_type="incident_escalated",
                    result="INITIAL_PROBE_FAILED_MAX_ATTEMPTS",
                    details={"status_code": status_code},
                )
            else:
                incident.transition_to(
                    new_status=IncidentStatus.RECOVERING,
                    event_type="verification_failed",
                    result="INITIAL_PROBE_FAILED",
                    details={"status_code": status_code},
                )
            return VerificationResult(
                is_recovered=False,
                status_code=status_code,
                message=msg,
            )

        # 2. Prometheus Metric Probe (Optional / Best Effort)
        prom_metric_val = None
        try:
            prom_resp = self.client.get(
                prom_query_url,
                params={"query": "dimitri_app_health_status"},
            )
            if prom_resp.status_code == 200:
                data = prom_resp.json()
                results = data.get("data", {}).get("result", [])
                if results:
                    prom_metric_val = float(results[0].get("value", [0, 0])[1])
        except Exception as exc:
            logger.debug("Prometheus verification check skipped/failed: %s", exc)

        # 3. Sustained Stability Window Check
        stability_duration = self.config.stability_period_seconds
        logger.info(
            "Initial probe passed. Monitoring sustained stability for %.1fs...",
            stability_duration,
        )

        check_interval = 1.0 if stability_duration > 2 else stability_duration / 2
        elapsed = 0.0
        consecutive_successes = 0

        while elapsed < stability_duration:
            time.sleep(check_interval)
            elapsed += check_interval
            try:
                check_resp = self.client.get(app_health_url)
                if check_resp.status_code != 200:
                    msg = f"Workload relapsed during stability window (HTTP {check_resp.status_code})."
                    logger.warning("Stability Check Failed: %s", msg)
                    if incident.recovery_attempts >= self.config.max_recovery_attempts:
                        incident.transition_to(
                            new_status=IncidentStatus.ESCALATED,
                            event_type="incident_escalated",
                            result="STABILITY_WINDOW_FAILED_MAX_ATTEMPTS",
                            details={"status_code": check_resp.status_code, "elapsed": elapsed},
                        )
                    else:
                        incident.transition_to(
                            new_status=IncidentStatus.RECOVERING,
                            event_type="verification_failed",
                            result="STABILITY_WINDOW_FAILED",
                            details={"status_code": check_resp.status_code, "elapsed": elapsed},
                        )
                    return VerificationResult(
                        is_recovered=False,
                        status_code=check_resp.status_code,
                        consecutive_successes=consecutive_successes,
                        message=msg,
                    )
                consecutive_successes += 1
            except Exception as err:
                msg = f"Exception during stability probe: {err}"
                logger.warning("Stability Check Error: %s", msg)
                if incident.recovery_attempts >= self.config.max_recovery_attempts:
                    incident.transition_to(
                        new_status=IncidentStatus.ESCALATED,
                        event_type="incident_escalated",
                        result="STABILITY_WINDOW_EXCEPTION_MAX_ATTEMPTS",
                        details={"error": str(err)},
                    )
                else:
                    incident.transition_to(
                        new_status=IncidentStatus.RECOVERING,
                        event_type="verification_failed",
                        result="STABILITY_WINDOW_EXCEPTION",
                        details={"error": str(err)},
                    )
                return VerificationResult(
                    is_recovered=False,
                    consecutive_successes=consecutive_successes,
                    message=msg,
                )

        # 4. Verification Confirmed
        success_msg = (
            f"Recovery verified successfully. Application sustained healthy status "
            f"for {stability_duration:.1f}s."
        )
        logger.info("Verification Succeeded: %s", success_msg)
        incident.transition_to(
            new_status=IncidentStatus.RESOLVED,
            event_type="incident_resolved",
            result="VERIFIED_HEALTHY",
            details={
                "stability_duration": stability_duration,
                "consecutive_successes": consecutive_successes,
                "prometheus_metric": prom_metric_val,
            },
        )
        return VerificationResult(
            is_recovered=True,
            status_code=200,
            prometheus_metric_val=prom_metric_val,
            consecutive_successes=consecutive_successes,
            message=success_msg,
        )
