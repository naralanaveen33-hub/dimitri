"""
Dimitri — Self-Healing Server (Phase 10)
Canary Deployment & Verification Manager
"""

import logging
import subprocess
import time
import httpx
from typing import Dict, List, Optional
from production.models import CanaryReport, ProductionConfig, ProductionDeploymentVerdict

logger = logging.getLogger("dimitri.production.canary")

APPROVED_CONTAINERS = {"dimitri-production-canary"}


class CanaryManager:
    """Provisions and monitors isolated candidate canary containers before production rollout."""

    def __init__(self, config: Optional[ProductionConfig] = None) -> None:
        self.config = config or ProductionConfig()

    def _validate_container_name(self, name: str) -> None:
        if name not in APPROVED_CONTAINERS:
            raise ValueError(f"Security Violation: Container name '{name}' is not in approved canary whitelist.")

    def run_canary_validation(
        self,
        incident_id: str,
        image_digest: str,
        monitoring_seconds: Optional[float] = None,
    ) -> CanaryReport:
        """
        Deploy canary container on localhost:8101, verify /health and /metrics,
        and observe stability across the observation window.
        """
        self._validate_container_name(self.config.canary_container_name)
        obs_window = monitoring_seconds if monitoring_seconds is not None else self.config.canary_monitoring_period_seconds
        start_time = time.time()
        container_id: Optional[str] = None
        failure_reasons: List[str] = []

        # 1. Clean up any previous stale canary container
        self.stop_canary()

        # 2. Start Canary Container
        logger.info(
            "Launching Canary container %s on %s:%d with image %s",
            self.config.canary_container_name,
            self.config.host_ip,
            self.config.canary_port,
            image_digest,
        )

        run_cmd = [
            "docker", "run", "-d",
            "--name", self.config.canary_container_name,
            "-p", f"{self.config.host_ip}:{self.config.canary_port}:8000",
            "--cpus", self.config.cpu_limit,
            "--memory", self.config.memory_limit,
            "--pids-limit", str(self.config.pids_limit),
            "--security-opt", "no-new-privileges:true",
            "-e", "APP_PORT=8000",
            "-e", "LOG_LEVEL=INFO",
            image_digest,
        ]

        try:
            res_run = subprocess.run(run_cmd, capture_output=True, text=True, timeout=30)
            if res_run.returncode != 0:
                msg = f"Failed to start canary container: {res_run.stderr.strip()}"
                logger.error(msg)
                return CanaryReport(
                    canary_container_name=self.config.canary_container_name,
                    canary_port=self.config.canary_port,
                    image_digest=image_digest,
                    health_check_status="FAILED",
                    duration_seconds=time.time() - start_time,
                    verdict=ProductionDeploymentVerdict.CANARY_FAILED,
                    failure_reasons=[msg],
                )
            container_id = res_run.stdout.strip()
        except Exception as exc:
            msg = f"Canary launch exception: {str(exc)}"
            logger.error(msg)
            return CanaryReport(
                canary_container_name=self.config.canary_container_name,
                canary_port=self.config.canary_port,
                image_digest=image_digest,
                health_check_status="FAILED",
                duration_seconds=time.time() - start_time,
                verdict=ProductionDeploymentVerdict.CANARY_FAILED,
                failure_reasons=[msg],
            )

        # 3. Health & Metrics Probes
        canary_base_url = f"http://{self.config.host_ip}:{self.config.canary_port}"
        health_ok = False
        metrics_ok = False

        for attempt in range(1, 10):
            time.sleep(1.0)
            try:
                r_health = httpx.get(f"{canary_base_url}/health", timeout=3.0)
                if r_health.status_code == 200 and r_health.json().get("status") == "healthy":
                    health_ok = True
                r_metrics = httpx.get(f"{canary_base_url}/metrics", timeout=3.0)
                if r_metrics.status_code == 200:
                    metrics_ok = True
                if health_ok and metrics_ok:
                    break
            except Exception:
                pass

        if not (health_ok and metrics_ok):
            msg = "Canary initial health or metrics check failed."
            failure_reasons.append(msg)
            self.stop_canary()
            return CanaryReport(
                canary_container_id=container_id,
                canary_container_name=self.config.canary_container_name,
                canary_port=self.config.canary_port,
                image_digest=image_digest,
                health_check_status="FAILED",
                duration_seconds=time.time() - start_time,
                verdict=ProductionDeploymentVerdict.CANARY_FAILED,
                failure_reasons=failure_reasons,
            )

        # 4. Observation Window
        logger.info("Canary healthy; entering %ds observation window...", obs_window)
        obs_start = time.time()
        restart_count = 0
        error_count = 0
        total_requests = 0

        while (time.time() - obs_start) < obs_window:
            time.sleep(1.0)
            try:
                r = httpx.get(f"{canary_base_url}/health", timeout=2.0)
                total_requests += 1
                if r.status_code != 200 or r.json().get("status") != "healthy":
                    error_count += 1
            except Exception:
                error_count += 1
                total_requests += 1

            # Check container restarts
            res_inspect = subprocess.run(
                ["docker", "inspect", "--format={{.RestartCount}}", self.config.canary_container_name],
                capture_output=True,
                text=True,
            )
            try:
                restart_count = int(res_inspect.stdout.strip() or "0")
            except ValueError:
                restart_count = 0

            if restart_count > self.config.max_restarts:
                msg = f"Canary container restarted ({restart_count} > {self.config.max_restarts})."
                failure_reasons.append(msg)
                break

            error_rate = (error_count / total_requests) if total_requests > 0 else 0.0
            if error_rate > self.config.max_error_rate:
                msg = f"Canary error rate {error_rate:.2%} exceeded threshold {self.config.max_error_rate:.2%}."
                failure_reasons.append(msg)
                break

        duration = time.time() - start_time
        final_error_rate = (error_count / total_requests) if total_requests > 0 else 0.0

        if failure_reasons:
            logger.warning("Canary FAILED: %s", failure_reasons)
            self.stop_canary()
            return CanaryReport(
                canary_container_id=container_id,
                canary_container_name=self.config.canary_container_name,
                canary_port=self.config.canary_port,
                image_digest=image_digest,
                health_check_status="FAILED",
                error_rate=final_error_rate,
                restart_count=restart_count,
                duration_seconds=duration,
                verdict=ProductionDeploymentVerdict.CANARY_FAILED,
                failure_reasons=failure_reasons,
            )

        logger.info("Canary VALIDATED successfully in %.1fs.", duration)
        return CanaryReport(
            canary_container_id=container_id,
            canary_container_name=self.config.canary_container_name,
            canary_port=self.config.canary_port,
            image_digest=image_digest,
            health_check_status="PASS",
            error_rate=final_error_rate,
            restart_count=restart_count,
            duration_seconds=duration,
            verdict=ProductionDeploymentVerdict.CANARY_VALIDATED,
            failure_reasons=[],
        )

    def stop_canary(self) -> None:
        """Stop and remove ephemeral canary container."""
        try:
            subprocess.run(
                ["docker", "rm", "-f", self.config.canary_container_name],
                capture_output=True,
                check=False,
            )
        except Exception as exc:
            logger.debug("Error stopping canary container: %s", exc)
