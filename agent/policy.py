"""
Dimitri — Self-Healing Server (Phase 4)
Policy Engine — Strict Whitelist & Safe Action Authorization
"""

import logging
from typing import List, Optional, Set
from pydantic import BaseModel

from models import Incident, RecoveryAction

logger = logging.getLogger("dimitri.policy")

# Strict immutable allowlist of authorized recovery actions
ALLOWED_RECOVERY_ACTIONS: Set[RecoveryAction] = {
    RecoveryAction.RESTART_CONTAINER,
    RecoveryAction.RETRY_HEALTH_CHECK,
}

# Strict immutable allowlist of monitored services eligible for remediation
ALLOWED_SERVICES: Set[str] = {
    "test-app",
    "dimitri-test-app",
}

# Forbidden command tokens (defense in depth)
DISALLOWED_SUBSTRINGS: List[str] = [
    "rm",
    "reboot",
    "shutdown",
    "kill",
    "chmod",
    "chown",
    "exec",
    "sh",
    "bash",
    "sudo",
    "curl",
    "wget",
    "python",
    "eval",
    "system",
    "docker",
]


class PolicyDecision(BaseModel):
    is_allowed: bool
    action: RecoveryAction
    service: str
    reason: str
    rejection_details: Optional[str] = None


class PolicyEngine:
    """Deterministic security gatekeeper for all remediation actions."""

    def __init__(
        self,
        allowed_actions: Optional[Set[RecoveryAction]] = None,
        allowed_services: Optional[Set[str]] = None,
    ) -> None:
        self.allowed_actions = allowed_actions or ALLOWED_RECOVERY_ACTIONS
        self.allowed_services = allowed_services or ALLOWED_SERVICES

    def evaluate_action(
        self, action: RecoveryAction, service: str, incident: Incident
    ) -> PolicyDecision:
        """
        Evaluate whether the requested recovery action is permitted for the given service.
        Rejects any action or service not on the explicit whitelist.
        """
        # 1. Validate service whitelist
        if service not in self.allowed_services:
            msg = f"Service '{service}' is not in the approved remediation whitelist ({self.allowed_services})."
            logger.error("Policy Violation: %s", msg)
            return PolicyDecision(
                is_allowed=False,
                action=action,
                service=service,
                reason="SERVICE_NOT_WHITELISTED",
                rejection_details=msg,
            )

        # 2. Validate action whitelist
        if action not in self.allowed_actions:
            msg = f"Action '{action.value}' is not in the approved remediation whitelist."
            logger.error("Policy Violation: %s", msg)
            return PolicyDecision(
                is_allowed=False,
                action=action,
                service=service,
                reason="ACTION_NOT_WHITELISTED",
                rejection_details=msg,
            )

        # 3. Defense-in-depth: check for forbidden command injection in service or action string
        for token in DISALLOWED_SUBSTRINGS:
            if token in service.lower() or token in action.value.lower():
                msg = f"Security check triggered: Disallowed substring '{token}' detected in remediation request."
                logger.critical("Security Breach Attempt Blocked: %s", msg)
                return PolicyDecision(
                    is_allowed=False,
                    action=action,
                    service=service,
                    reason="SUSPICIOUS_PAYLOAD_DETECTED",
                    rejection_details=msg,
                )

        # 4. Action approved
        logger.info(
            "Policy Approved: action=%s authorized for service=%s (Incident: %s)",
            action.value,
            service,
            incident.incident_id,
        )
        return PolicyDecision(
            is_allowed=True,
            action=action,
            service=service,
            reason="ACTION_AUTHORIZED_BY_POLICY",
        )
