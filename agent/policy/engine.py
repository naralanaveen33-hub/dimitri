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
    rejection_code: Optional[str] = None


class PolicyEngine:
    """Evaluates proposed self-healing remediation actions against safety rules."""

    def __init__(self, allowed_services: Optional[Set[str]] = None) -> None:
        self.allowed_services = allowed_services or ALLOWED_SERVICES

    def evaluate_action(
        self,
        action: RecoveryAction,
        service: str,
        incident: Incident,
    ) -> PolicyDecision:
        """
        Validates:
        1. Action is in the strict recovery action allowlist.
        2. Service is in the strict service allowlist.
        3. No dangerous command tokens are present.
        """
        # Rule 1: Action Whitelist Validation
        if action not in ALLOWED_RECOVERY_ACTIONS:
            logger.warning(
                "Policy Rejection: Action '%s' is not in ALLOWED_RECOVERY_ACTIONS whitelist.",
                action.value,
            )
            return PolicyDecision(
                is_allowed=False,
                action=action,
                service=service,
                reason="ACTION_NOT_WHITELISTED",
                rejection_code="ACTION_NOT_WHITELISTED",
            )

        # Rule 2: Service Whitelist Validation
        if service not in self.allowed_services:
            logger.warning(
                "Policy Rejection: Target service '%s' is not in ALLOWED_SERVICES whitelist.",
                service,
            )
            return PolicyDecision(
                is_allowed=False,
                action=action,
                service=service,
                reason="SERVICE_NOT_WHITELISTED",
                rejection_code="SERVICE_NOT_WHITELISTED",
            )

        # Rule 3: Injection & Token Defense Check
        for token in DISALLOWED_SUBSTRINGS:
            if token in service.lower() or token in action.value.lower():
                logger.warning(
                    "Policy Rejection: Dangerous token '%s' detected in request.",
                    token,
                )
                return PolicyDecision(
                    is_allowed=False,
                    action=action,
                    service=service,
                    reason=f"Disallowed substring token '{token}' detected.",
                    rejection_code="DISALLOWED_TOKEN_DETECTED",
                )

        logger.info(
            "Policy Approval: Action '%s' authorized on service '%s' for Incident '%s'.",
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
