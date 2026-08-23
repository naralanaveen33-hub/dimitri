"""
Dimitri — Self-Healing Server (Phase 9)
Autonomy Policy Engine & Level Enforcement
"""

import logging
from enum import Enum, IntEnum
from typing import Dict, Optional
from pydantic import BaseModel, Field

logger = logging.getLogger("dimitri.policy.autonomy")


class AutonomyLevel(IntEnum):
    """
    Explicit hierarchical autonomy levels.
    LEVEL 1: Monitor, detect, diagnose, notify (no modifications/restarts).
    LEVEL 2: Infrastructure recovery (restart container, retry health check). (DEFAULT)
    LEVEL 3: Code patch generation & sandbox validation (no deployments).
    LEVEL 4: Staging deployment, monitoring, and rollback.
    LEVEL 5: Production deployment & rollback (DISABLED in Phase 9).
    """
    DETECT = 1
    INFRASTRUCTURE_RECOVERY = 2
    CODE_PATCH_GENERATION = 3
    STAGING_AUTONOMY = 4
    PRODUCTION_AUTONOMY = 5


class AutonomyAction(str, Enum):
    DETECT_INCIDENT = "DETECT_INCIDENT"
    DIAGNOSE_ERROR = "DIAGNOSE_ERROR"
    RESTART_CONTAINER = "RESTART_CONTAINER"
    RETRY_HEALTH_CHECK = "RETRY_HEALTH_CHECK"
    GENERATE_PATCH = "GENERATE_PATCH"
    VALIDATE_PATCH = "VALIDATE_PATCH"
    DEPLOY_STAGING = "DEPLOY_STAGING"
    ROLLBACK_STAGING = "ROLLBACK_STAGING"
    DEPLOY_PRODUCTION = "DEPLOY_PRODUCTION"
    ROLLBACK_PRODUCTION = "ROLLBACK_PRODUCTION"


class PolicyDecisionStatus(str, Enum):
    ALLOWED = "ALLOWED"
    APPROVAL_REQUIRED = "APPROVAL_REQUIRED"
    FORBIDDEN = "FORBIDDEN"


class PolicyDecision(BaseModel):
    action: AutonomyAction
    decision: PolicyDecisionStatus
    required_level: AutonomyLevel
    current_level: AutonomyLevel
    reason: str
    message: str = ""


ACTION_REQUIRED_LEVELS: Dict[AutonomyAction, AutonomyLevel] = {
    AutonomyAction.DETECT_INCIDENT: AutonomyLevel.DETECT,
    AutonomyAction.DIAGNOSE_ERROR: AutonomyLevel.DETECT,
    AutonomyAction.RETRY_HEALTH_CHECK: AutonomyLevel.INFRASTRUCTURE_RECOVERY,
    AutonomyAction.RESTART_CONTAINER: AutonomyLevel.INFRASTRUCTURE_RECOVERY,
    AutonomyAction.GENERATE_PATCH: AutonomyLevel.CODE_PATCH_GENERATION,
    AutonomyAction.VALIDATE_PATCH: AutonomyLevel.CODE_PATCH_GENERATION,
    AutonomyAction.DEPLOY_STAGING: AutonomyLevel.STAGING_AUTONOMY,
    AutonomyAction.ROLLBACK_STAGING: AutonomyLevel.STAGING_AUTONOMY,
    AutonomyAction.DEPLOY_PRODUCTION: AutonomyLevel.PRODUCTION_AUTONOMY,
    AutonomyAction.ROLLBACK_PRODUCTION: AutonomyLevel.PRODUCTION_AUTONOMY,
}


class AutonomyPolicyEngine:
    """Evaluates requested operational actions against the configured Dimitri autonomy level."""

    def __init__(self, current_level: int = 2, production_deployment_enabled: bool = False) -> None:
        self.current_level = self._validate_level(current_level)
        self.production_deployment_enabled = production_deployment_enabled

    def _validate_level(self, level: int) -> AutonomyLevel:
        try:
            val = int(level)
            if val not in [1, 2, 3, 4, 5]:
                raise ValueError(f"Invalid autonomy level {val}. Must be between 1 and 5.")
            return AutonomyLevel(val)
        except Exception as exc:
            logger.error("Configuration error in autonomy level '%s': %s; falling back to LEVEL 2", level, exc)
            return AutonomyLevel.INFRASTRUCTURE_RECOVERY

    def set_level(self, level: int) -> None:
        self.current_level = self._validate_level(level)
        logger.info("Updated Dimitri Autonomy Level to: %s (Level %d)", self.current_level.name, self.current_level.value)

    def evaluate_action(self, action: AutonomyAction) -> PolicyDecision:
        """
        Evaluate if action is permitted at current autonomy level:
        - Production deployment requires Level 5 AND production_deployment_enabled=True.
        - If production_deployment_enabled=False -> FORBIDDEN.
        - If action required level <= current level -> ALLOWED.
        - If action required level > current level -> APPROVAL_REQUIRED.
        """
        required = ACTION_REQUIRED_LEVELS.get(action, AutonomyLevel.PRODUCTION_AUTONOMY)

        if action in (AutonomyAction.DEPLOY_PRODUCTION, AutonomyAction.ROLLBACK_PRODUCTION):
            if not self.production_deployment_enabled:
                msg = "Production deployment is disabled via feature flag (DIMITRI_PRODUCTION_DEPLOYMENT_ENABLED=false)."
                logger.warning("Action %s is FORBIDDEN: %s", action.value, msg)
                return PolicyDecision(
                    action=action,
                    decision=PolicyDecisionStatus.FORBIDDEN,
                    required_level=required,
                    current_level=self.current_level,
                    reason="PRODUCTION_DEPLOYMENT_NOT_ALLOWED",
                    message=msg,
                )

        if self.current_level >= required:
            msg = f"Action {action.value} is permitted at current autonomy level {self.current_level.name} (Requires Level {required.value})."
            return PolicyDecision(
                action=action,
                decision=PolicyDecisionStatus.ALLOWED,
                required_level=required,
                current_level=self.current_level,
                reason="ACTION_PERMITTED_BY_POLICY",
                message=msg,
            )
        else:
            msg = f"Action {action.value} requires Level {required.value} ({required.name}) but current autonomy is Level {self.current_level.value} ({self.current_level.name}). Human approval required."
            logger.info("Autonomy Gate: %s", msg)
            return PolicyDecision(
                action=action,
                decision=PolicyDecisionStatus.APPROVAL_REQUIRED,
                required_level=required,
                current_level=self.current_level,
                reason="APPROVAL_REQUIRED_ABOVE_CURRENT_LEVEL",
                message=msg,
            )
