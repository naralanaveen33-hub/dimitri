"""
Dimitri — Self-Healing Server (Phase 10)
Production Deployment Mutual Exclusion Lock
"""

import logging
import threading
import time
from typing import Optional

logger = logging.getLogger("dimitri.production.lock")


class DeploymentLockError(Exception):
    """Raised when a concurrent production deployment is attempted."""
    pass


class DeploymentLock:
    """Thread-safe mutual exclusion gatekeeper for production deployments."""

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._active_deployment_id: Optional[str] = None
        self._locked_at: Optional[float] = None

    @property
    def is_locked(self) -> bool:
        return self._active_deployment_id is not None

    @property
    def active_deployment_id(self) -> Optional[str]:
        return self._active_deployment_id

    def acquire(self, deployment_id: str) -> None:
        """Acquire the deployment lock or raise DeploymentLockError."""
        acquired = self._lock.acquire(blocking=False)
        if not acquired or self._active_deployment_id is not None:
            if acquired:
                self._lock.release()
            msg = f"DEPLOYMENT_ALREADY_IN_PROGRESS: Deployment '{self._active_deployment_id}' is currently active."
            logger.warning("Deployment lock collision: %s", msg)
            raise DeploymentLockError(msg)

        self._active_deployment_id = deployment_id
        self._locked_at = time.time()
        logger.info("Acquired production deployment lock for %s", deployment_id)

    def release(self, deployment_id: str) -> None:
        """Release the lock if held by this deployment."""
        if self._active_deployment_id == deployment_id:
            self._active_deployment_id = None
            self._locked_at = None
            if self._lock.locked():
                self._lock.release()
            logger.info("Released production deployment lock for %s", deployment_id)
