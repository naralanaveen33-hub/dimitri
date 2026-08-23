"""
Dimitri — Self-Healing Server (Phase 10)
Production Deployer & Replacement Engine
"""

import logging
import subprocess
import time
import uuid
import httpx
from typing import Dict, List, Optional, Tuple
from production.models import (
    PreDeploymentSnapshot,
    ProductionConfig,
    ProductionDeploymentVerdict,
)

logger = logging.getLogger("dimitri.production.deployer")

APPROVED_PRODUCTION_CONTAINERS = {"dimitri-test-app"}


class ProductionDeployer:
    """Safely replaces production workload containers with verified candidate images."""

    def __init__(self, config: Optional[ProductionConfig] = None) -> None:
        self.config = config or ProductionConfig()

    def capture_pre_deployment_snapshot(
        self,
        incident_id: str,
        approval_id: str,
        git_commit: str,
    ) -> PreDeploymentSnapshot:
        """Capture immutable state of the running production container before modification."""
        container_name = self.config.container_name
        snapshot_id = f"SNAP-{int(time.time())}-{uuid.uuid4().hex[:6].upper()}"

        try:
            res_id = subprocess.run(
                ["docker", "inspect", "--format={{.Id}}", container_name],
                capture_output=True,
                text=True,
                check=True,
            )
            container_id = res_id.stdout.strip()
        except Exception as exc:
            logger.warning("Could not inspect existing production container ID: %s; using placeholder", exc)
            container_id = "unknown-initial-container"

        try:
            res_img_tag = subprocess.run(
                ["docker", "inspect", "--format={{.Config.Image}}", container_name],
                capture_output=True,
                text=True,
                check=True,
            )
            image_tag = res_img_tag.stdout.strip() or "dimitri-test-app:latest"
        except Exception:
            image_tag = "dimitri-test-app:latest"

        try:
            res_img_id = subprocess.run(
                ["docker", "inspect", "--format={{.Image}}", container_name],
                capture_output=True,
                text=True,
                check=True,
            )
            image_digest = res_img_id.stdout.strip() or image_tag
        except Exception:
            image_digest = image_tag

        snapshot = PreDeploymentSnapshot(
            snapshot_id=snapshot_id,
            incident_id=incident_id,
            approval_id=approval_id,
            container_id=container_id,
            container_name=container_name,
            image_tag=image_tag,
            image_digest=image_digest,
            git_commit=git_commit,
            created_at=time.time(),
        )
        logger.info("Recorded Pre-Deployment Snapshot %s (Image: %s)", snapshot_id, image_digest)
        return snapshot

    def replace_production_container(self, candidate_image: str) -> Tuple[bool, Optional[str], List[str]]:
        """
        Stop existing production container and launch candidate image on port 8000.
        Returns (success: bool, new_container_id: Optional[str], errors: List[str]).
        """
        container_name = self.config.container_name
        errors = []
        logger.info("Initiating production container replacement for %s with %s", container_name, candidate_image)

        # 1. Stop and remove existing production container
        try:
            subprocess.run(["docker", "rm", "-f", container_name], capture_output=True, check=False)
        except Exception as exc:
            errors.append(f"Failed to remove previous container: {str(exc)}")

        # 2. Launch replacement container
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
            candidate_image,
        ]

        try:
            res_run = subprocess.run(run_cmd, capture_output=True, text=True, timeout=30)
            if res_run.returncode != 0:
                err_msg = f"Production container launch failed: {res_run.stderr.strip()}"
                errors.append(err_msg)
                return False, None, errors
            new_container_id = res_run.stdout.strip()
        except Exception as exc:
            err_msg = f"Production container run exception: {str(exc)}"
            errors.append(err_msg)
            return False, None, errors

        # 3. Immediate health check verification
        prod_url = f"http://{self.config.host_ip}:{self.config.host_port}"
        health_ok = False
        metrics_ok = False

        for _ in range(10):
            time.sleep(1.0)
            try:
                r_health = httpx.get(f"{prod_url}/health", timeout=3.0)
                if r_health.status_code == 200 and r_health.json().get("status") == "healthy":
                    health_ok = True
                r_metrics = httpx.get(f"{prod_url}/metrics", timeout=3.0)
                if r_metrics.status_code == 200:
                    metrics_ok = True
                if health_ok and metrics_ok:
                    break
            except Exception:
                pass

        if not (health_ok and metrics_ok):
            errors.append("Production replacement initial healthcheck probe failed.")
            return False, new_container_id, errors

        logger.info("Production container successfully replaced and initial health probe verified.")
        return True, new_container_id, []

    def monitor_production_stability(
        self,
        monitoring_seconds: Optional[float] = None,
    ) -> Tuple[bool, List[str]]:
        """
        Observe production container stability over post-deployment monitoring window.
        """
        obs_window = monitoring_seconds if monitoring_seconds is not None else self.config.production_monitoring_period_seconds
        prod_url = f"http://{self.config.host_ip}:{self.config.host_port}"
        start_time = time.time()
        error_count = 0
        total_requests = 0
        errors = []

        logger.info("Entering production post-deployment monitoring window (%ds)...", obs_window)

        while (time.time() - start_time) < obs_window:
            time.sleep(1.0)
            try:
                r = httpx.get(f"{prod_url}/health", timeout=2.0)
                total_requests += 1
                if r.status_code != 200 or r.json().get("status") != "healthy":
                    error_count += 1
            except Exception:
                error_count += 1
                total_requests += 1

            # Check container restarts
            res_inspect = subprocess.run(
                ["docker", "inspect", "--format={{.RestartCount}}", self.config.container_name],
                capture_output=True,
                text=True,
            )
            try:
                restarts = int(res_inspect.stdout.strip() or "0")
            except ValueError:
                restarts = 0

            if restarts > self.config.max_restarts:
                errors.append(f"Production container restarted unexpectedly ({restarts} > {self.config.max_restarts}).")
                break

            err_rate = (error_count / total_requests) if total_requests > 0 else 0.0
            if err_rate > self.config.max_error_rate:
                errors.append(f"Production error rate {err_rate:.2%} exceeded threshold {self.config.max_error_rate:.2%}.")
                break

        if errors:
            logger.error("Production post-deployment monitoring FAILED: %s", errors)
            return False, errors

        logger.info("Production post-deployment monitoring SUCCESSFUL.")
        return True, []
