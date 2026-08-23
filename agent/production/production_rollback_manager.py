"""
Dimitri — Self-Healing Server (Phase 10)
Automatic Production Rollback Engine & Disaster Recovery
"""

import logging
import subprocess
import time
import uuid
import httpx
from typing import Optional
from production.models import (
    PreDeploymentSnapshot,
    ProductionConfig,
    ProductionDeploymentVerdict,
    ProductionRollbackReport,
)

logger = logging.getLogger("dimitri.production.rollback")


class ProductionRollbackManager:
    """Safely and autonomously restores known-good production containers if a candidate deployment fails."""

    def __init__(self, config: Optional[ProductionConfig] = None) -> None:
        self.config = config or ProductionConfig()

    def execute_production_rollback(
        self,
        incident_id: str,
        failed_image_digest: str,
        snapshot: PreDeploymentSnapshot,
        trigger_reason: str,
    ) -> ProductionRollbackReport:
        """
        Stop failed production container and restore known-good image from snapshot.
        Maximum 1 automatic rollback attempt.
        """
        rollback_id = f"PROD-RB-{int(time.time())}-{uuid.uuid4().hex[:6].upper()}"
        start_time = time.time()
        container_name = self.config.container_name
        restored_image = snapshot.image_tag or snapshot.image_digest

        logger.critical(
            "INITIATING PRODUCTION ROLLBACK %s for Incident %s: Reverting from %s to Known-Good %s (Trigger: %s)",
            rollback_id,
            incident_id,
            failed_image_digest,
            restored_image,
            trigger_reason,
        )

        # 1. Stop failed candidate container
        try:
            subprocess.run(["docker", "rm", "-f", container_name], capture_output=True, check=False)
        except Exception as exc:
            logger.error("Error stopping failed production container during rollback: %s", exc)

        # 2. Relaunch known-good image
        run_cmd = [
            "docker", "run", "-d",
            "--name", container_name,
            "--network", "dimitri-network",
            "-p", f"{self.config.host_ip}:{self.config.host_port}:8000",
            "--cpus", self.config.cpu_limit,
            "--memory", self.config.memory_limit,
            "--pids-limit", str(self.config.pids_limit),
            "--security-opt", "no-new-privileges:true",
            "-e", "APP_PORT=8000",
            "-e", "LOG_LEVEL=INFO",
            restored_image,
        ]

        try:
            res_run = subprocess.run(run_cmd, capture_output=True, text=True, timeout=30)
            if res_run.returncode != 0:
                msg = f"Rollback failed to deploy known-good image: {res_run.stderr.strip()}"
                logger.critical("CRITICAL PRODUCTION ESCALATION: %s", msg)
                return ProductionRollbackReport(
                    rollback_id=rollback_id,
                    incident_id=incident_id,
                    failed_image_digest=failed_image_digest,
                    restored_image_digest=restored_image,
                    rollback_status=ProductionDeploymentVerdict.CRITICAL_ESCALATION,
                    rollback_trigger_reason=f"{trigger_reason} | Rollback launch failure: {msg}",
                    health_verified=False,
                    duration_seconds=time.time() - start_time,
                )
            restored_container_id = res_run.stdout.strip()
        except Exception as exc:
            msg = f"Rollback launch exception: {str(exc)}"
            logger.critical("CRITICAL PRODUCTION ESCALATION: %s", msg)
            return ProductionRollbackReport(
                rollback_id=rollback_id,
                incident_id=incident_id,
                failed_image_digest=failed_image_digest,
                restored_image_digest=restored_image,
                rollback_status=ProductionDeploymentVerdict.CRITICAL_ESCALATION,
                rollback_trigger_reason=f"{trigger_reason} | Rollback exception: {msg}",
                health_verified=False,
                duration_seconds=time.time() - start_time,
            )

        # 3. Verify health of restored image
        prod_url = f"http://{self.config.host_ip}:{self.config.host_port}"
        health_ok = False

        for _ in range(10):
            time.sleep(1.0)
            try:
                r_health = httpx.get(f"{prod_url}/health", timeout=3.0)
                if r_health.status_code == 200 and r_health.json().get("status") == "healthy":
                    health_ok = True
                    break
            except Exception:
                pass

        duration = time.time() - start_time

        if not health_ok:
            logger.critical("CRITICAL PRODUCTION ESCALATION: Restored known-good image failed post-rollback health verification.")
            return ProductionRollbackReport(
                rollback_id=rollback_id,
                incident_id=incident_id,
                failed_image_digest=failed_image_digest,
                restored_image_digest=restored_image,
                restored_container_id=restored_container_id,
                rollback_status=ProductionDeploymentVerdict.CRITICAL_ESCALATION,
                rollback_trigger_reason=f"{trigger_reason} | Restored image failed health check",
                health_verified=False,
                duration_seconds=duration,
            )

        logger.info("PRODUCTION ROLLBACK SUCCESSFUL: Restored known-good version %s in %.1fs.", restored_image, duration)
        return ProductionRollbackReport(
            rollback_id=rollback_id,
            incident_id=incident_id,
            failed_image_digest=failed_image_digest,
            restored_image_digest=restored_image,
            restored_container_id=restored_container_id,
            rollback_status=ProductionDeploymentVerdict.ROLLBACK_SUCCESS,
            rollback_trigger_reason=trigger_reason,
            health_verified=True,
            duration_seconds=duration,
        )
