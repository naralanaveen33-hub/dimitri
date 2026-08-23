"""
Dimitri — Self-Healing Server (Phase 4)
Remediation Engine — Safe Recovery Execution with Rate Limiting & Cooldowns
"""

import logging
import time
from typing import Any, Dict, Optional
import httpx

from config import AgentConfig, config as default_config
from models import Incident, IncidentStatus, RecoveryAction

logger = logging.getLogger("dimitri.remediation")


class RemediationResult:
    def __init__(
        self,
        success: bool,
        action: RecoveryAction,
        message: str,
        attempt: int,
        details: Optional[Dict[str, Any]] = None,
    ) -> None:
        self.success = success
        self.action = action
        self.message = message
        self.attempt = attempt
        self.details = details or {}


class RemediationEngine:
    """Safely coordinates container remediation through the recovery helper."""

    def __init__(
        self,
        agent_config: Optional[AgentConfig] = None,
        http_client: Optional[httpx.Client] = None,
    ) -> None:
        self.config = agent_config or default_config
        self.client = http_client or httpx.Client(timeout=15.0)
        self.last_recovery_time: Dict[str, float] = {}

    def execute_recovery(
        self, incident: Incident, action: RecoveryAction
    ) -> RemediationResult:
        """
        Execute an approved recovery action against the affected service.
        Enforces maximum attempt limits and cooldown windows.
        """
        service = incident.service

        # 1. Check max attempt limit
        if incident.recovery_attempts >= self.config.max_recovery_attempts:
            msg = (
                f"Maximum recovery attempts ({self.config.max_recovery_attempts}) exceeded "
                f"for incident {incident.incident_id}. Escalating to human."
            )
            logger.critical("Escalation Triggered: %s", msg)
            incident.transition_to(
                new_status=IncidentStatus.ESCALATED,
                event_type="incident_escalated",
                result="MAX_ATTEMPTS_EXCEEDED",
                details={"max_attempts": self.config.max_recovery_attempts},
            )
            return RemediationResult(
                success=False,
                action=action,
                message=msg,
                attempt=incident.recovery_attempts,
            )

        # 2. Check cooldown window
        now = time.time()
        last_time = self.last_recovery_time.get(service, 0.0)
        time_since_last = now - last_time
        if incident.recovery_attempts > 0 and time_since_last < self.config.cooldown_seconds:
            wait_needed = self.config.cooldown_seconds - time_since_last
            logger.info(
                "Recovery cooldown active for %s. Sleeping %.2f seconds.",
                service,
                wait_needed,
            )
            time.sleep(wait_needed)

        # 3. Increment attempt and transition state
        incident.recovery_attempts += 1
        incident.recovery_action = action
        incident.transition_to(
            new_status=IncidentStatus.RECOVERING,
            event_type="recovery_started",
            details={
                "action": action.value,
                "attempt": incident.recovery_attempts,
                "max_attempts": self.config.max_recovery_attempts,
            },
        )
        self.last_recovery_time[service] = time.time()

        # 4. Dispatch action
        if action == RecoveryAction.RETRY_HEALTH_CHECK:
            logger.info("Executing retry_health_check for service %s", service)
            time.sleep(0.1)
            return RemediationResult(
                success=True,
                action=action,
                message="Health check retry probe initiated.",
                attempt=incident.recovery_attempts,
            )

        if action == RecoveryAction.RESTART_CONTAINER:
            return self._restart_container(incident, service)

        return RemediationResult(
            success=False,
            action=action,
            message=f"Action {action.value} not actionable in remediation engine.",
            attempt=incident.recovery_attempts,
        )

    def _restart_container(self, incident: Incident, service: str) -> RemediationResult:
        """Call the isolated recovery helper microservice."""
        helper_url = f"{self.config.recovery_helper_url.rstrip('/')}/services/{service}/restart"
        logger.info(
            "Calling Recovery Helper: POST %s (Attempt %d/%d)",
            helper_url,
            incident.recovery_attempts,
            self.config.max_recovery_attempts,
        )

        try:
            resp = self.client.post(helper_url)
            if resp.status_code == 200:
                data = resp.json()
                logger.info(
                    "Recovery helper succeeded for %s: %s", service, data.get("message")
                )
                incident.transition_to(
                    new_status=IncidentStatus.VERIFYING,
                    event_type="recovery_attempt_success",
                    details=data,
                )
                return RemediationResult(
                    success=True,
                    action=RecoveryAction.RESTART_CONTAINER,
                    message=data.get("message", "Container restart requested successfully."),
                    attempt=incident.recovery_attempts,
                    details=data,
                )
            else:
                err_msg = f"Recovery helper returned HTTP {resp.status_code}: {resp.text}"
                logger.error("Recovery helper failed: %s", err_msg)
                if incident.recovery_attempts >= self.config.max_recovery_attempts:
                    incident.transition_to(
                        new_status=IncidentStatus.ESCALATED,
                        event_type="incident_escalated",
                        result="MAX_ATTEMPTS_EXCEEDED",
                        details={"http_status": resp.status_code, "response": resp.text},
                    )
                else:
                    incident.transition_to(
                        new_status=IncidentStatus.RECOVERING,
                        event_type="recovery_attempt_failed",
                        details={"http_status": resp.status_code, "response": resp.text},
                    )
                return RemediationResult(
                    success=False,
                    action=RecoveryAction.RESTART_CONTAINER,
                    message=err_msg,
                    attempt=incident.recovery_attempts,
                )
        except Exception as exc:
            err_msg = f"Failed to connect to recovery helper: {exc}"
            logger.error("Recovery helper connection error: %s", err_msg)
            if incident.recovery_attempts >= self.config.max_recovery_attempts:
                incident.transition_to(
                    new_status=IncidentStatus.ESCALATED,
                    event_type="incident_escalated",
                    result="MAX_ATTEMPTS_EXCEEDED",
                    details={"error": str(exc)},
                )
            else:
                incident.transition_to(
                    new_status=IncidentStatus.RECOVERING,
                    event_type="recovery_attempt_failed",
                    details={"error": str(exc)},
                )
            return RemediationResult(
                success=False,
                action=RecoveryAction.RESTART_CONTAINER,
                message=err_msg,
                attempt=incident.recovery_attempts,
            )
