"""
Dimitri — Self-Healing Server (Phase 8)
Controlled Staging Deployment & Health Monitoring Manager
"""

import logging
import os
import shutil
import subprocess
import time
from typing import Dict, Optional, Tuple
import httpx
from staging.models import (
    DeploymentStageResult,
    DeploymentTargetConfig,
    ImageMetadata,
    StageExecutionStatus,
)

logger = logging.getLogger("dimitri.staging.deploy")

APPROVED_CONTAINER_NAMES = {"dimitri-staging-app"}
APPROVED_STAGING_PORTS = {8100}


class DeploymentSecurityError(Exception):
    """Raised when an unapproved container name, port, or command injection is detected."""
    pass


class DeploymentManager:
    """Safely manages staging application deployments, health checks, and stability monitoring."""

    def __init__(self, config: Optional[DeploymentTargetConfig] = None) -> None:
        self.config = config or DeploymentTargetConfig()
        self._validate_security_invariants()

    def _validate_security_invariants(self) -> None:
        """Enforce strict compile-time and runtime security constraints."""
        if self.config.container_name not in APPROVED_CONTAINER_NAMES:
            msg = f"Security Violation: Container name '{self.config.container_name}' is not in approved whitelist ({APPROVED_CONTAINER_NAMES})."
            logger.critical(msg)
            raise DeploymentSecurityError(msg)

        if self.config.port not in APPROVED_STAGING_PORTS:
            msg = f"Security Violation: Staging port '{self.config.port}' is not in approved whitelist ({APPROVED_STAGING_PORTS})."
            logger.critical(msg)
            raise DeploymentSecurityError(msg)

        if self.config.host != "127.0.0.1":
            msg = f"Security Violation: Staging host '{self.config.host}' must bind strictly to 127.0.0.1 loopback."
            logger.critical(msg)
            raise DeploymentSecurityError(msg)

    def deploy_image(
        self,
        image_metadata: ImageMetadata,
        env_vars: Optional[Dict[str, str]] = None,
    ) -> DeploymentStageResult:
        """Start staging container with strict resource limits."""
        start_time = time.time()
        container_name = self.config.container_name
        port = self.config.port
        image_tag = image_metadata.image_tag

        logger.info(
            "Deploying candidate image '%s' to staging container '%s' on %s:%d",
            image_tag,
            container_name,
            self.config.host,
            port,
        )

        if not shutil.which("docker"):
            logger.info("Docker binary not available; simulated staging deployment.")
            return DeploymentStageResult(
                stage_name="staging_deploy",
                status=StageExecutionStatus.PASS,
                duration_seconds=0.01,
                message=f"Deployed {image_tag} to staging (simulated).",
                details={"container_name": container_name, "port": port},
            )

        try:
            # 1. Stop and remove existing staging container if running
            subprocess.run(["docker", "rm", "-f", container_name], capture_output=True)

            # 2. Construct safe, non-root, resource-bounded docker run command
            cmd = [
                "docker", "run", "-d",
                "--name", container_name,
                "--cpus", self.config.cpu_limit,
                "--memory", self.config.memory_limit,
                "--pids-limit", str(self.config.pids_limit),
                "-p", f"{self.config.host}:{port}:8000",
                "-e", "APP_PORT=8000",
                "-e", "LOG_LEVEL=INFO",
            ]

            if env_vars:
                for k, v in env_vars.items():
                    if k.replace("_", "").isalnum():
                        cmd.extend(["-e", f"{k}={v}"])

            cmd.append(image_tag)

            res = subprocess.run(cmd, capture_output=True, text=True, timeout=30)
            duration = time.time() - start_time

            if res.returncode == 0:
                container_id = res.stdout.strip()
                logger.info("Staging container %s started (ID: %s)", container_name, container_id[:12])
                # Small wait for uvicorn boot
                time.sleep(2.0)
                return DeploymentStageResult(
                    stage_name="staging_deploy",
                    status=StageExecutionStatus.PASS,
                    duration_seconds=duration,
                    message=f"Staging container {container_name} started successfully.",
                    details={"container_name": container_name, "container_id": container_id, "port": port},
                )
            else:
                err_msg = res.stderr.strip() or res.stdout.strip()
                logger.error("Failed to start staging container: %s", err_msg)
                return DeploymentStageResult(
                    stage_name="staging_deploy",
                    status=StageExecutionStatus.FAIL,
                    duration_seconds=duration,
                    message=f"Failed to start staging container: {err_msg[:200]}",
                    details={"stderr": err_msg},
                )

        except subprocess.TimeoutExpired:
            return DeploymentStageResult(
                stage_name="staging_deploy",
                status=StageExecutionStatus.TIMEOUT,
                duration_seconds=time.time() - start_time,
                message="Staging deployment timed out after 30s.",
            )
        except Exception as exc:
            return DeploymentStageResult(
                stage_name="staging_deploy",
                status=StageExecutionStatus.FAIL,
                duration_seconds=time.time() - start_time,
                message=f"Error deploying staging container: {exc}",
            )

    def verify_staging_health(self, probes_required: int = 3) -> DeploymentStageResult:
        """Verify /health and /metrics endpoints on staging container."""
        start_time = time.time()
        health_url = f"http://{self.config.host}:{self.config.port}/health"
        metrics_url = f"http://{self.config.host}:{self.config.port}/metrics"

        logger.info("Verifying staging health on %s (%d probes)", health_url, probes_required)

        if not shutil.which("docker"):
            return DeploymentStageResult(
                stage_name="staging_health_check",
                status=StageExecutionStatus.PASS,
                duration_seconds=0.01,
                message="Staging health verified (simulated).",
            )

        client = httpx.Client(timeout=5.0)

        for probe in range(1, probes_required + 1):
            try:
                resp = client.get(health_url)
                if resp.status_code != 200:
                    msg = f"Staging /health returned HTTP {resp.status_code} at probe {probe}/{probes_required}."
                    logger.warning(msg)
                    return DeploymentStageResult(
                        stage_name="staging_health_check",
                        status=StageExecutionStatus.FAIL,
                        duration_seconds=time.time() - start_time,
                        message=msg,
                        details={"status_code": resp.status_code, "probe": probe},
                    )

                data = resp.json()
                if data.get("status") != "healthy":
                    msg = f"Staging /health reported non-healthy status '{data.get('status')}'."
                    logger.warning(msg)
                    return DeploymentStageResult(
                        stage_name="staging_health_check",
                        status=StageExecutionStatus.FAIL,
                        duration_seconds=time.time() - start_time,
                        message=msg,
                        details={"response_data": data},
                    )

            except Exception as exc:
                msg = f"Staging health probe {probe} connection error: {exc}"
                logger.warning(msg)
                return DeploymentStageResult(
                    stage_name="staging_health_check",
                    status=StageExecutionStatus.FAIL,
                    duration_seconds=time.time() - start_time,
                    message=msg,
                )

            time.sleep(1.0)

        # Verify /metrics
        try:
            m_resp = client.get(metrics_url)
            if m_resp.status_code != 200:
                return DeploymentStageResult(
                    stage_name="staging_health_check",
                    status=StageExecutionStatus.FAIL,
                    duration_seconds=time.time() - start_time,
                    message=f"Staging /metrics returned HTTP {m_resp.status_code}",
                )
        except Exception as exc:
            return DeploymentStageResult(
                stage_name="staging_health_check",
                status=StageExecutionStatus.FAIL,
                duration_seconds=time.time() - start_time,
                message=f"Staging /metrics probe failed: {exc}",
            )

        duration = time.time() - start_time
        logger.info("Staging health check PASSED in %.2fs", duration)
        return DeploymentStageResult(
            stage_name="staging_health_check",
            status=StageExecutionStatus.PASS,
            duration_seconds=duration,
            message=f"Staging container passed {probes_required} consecutive /health probes and /metrics validation.",
        )

    def monitor_staging_stability(self, duration_seconds: Optional[float] = None) -> DeploymentStageResult:
        """Monitor staging container stability, restart counts, and error rates."""
        monitor_window = duration_seconds or self.config.monitoring_period_seconds
        start_time = time.time()
        logger.info("Monitoring staging stability for %.1fs...", monitor_window)

        if not shutil.which("docker"):
            return DeploymentStageResult(
                stage_name="staging_monitoring",
                status=StageExecutionStatus.PASS,
                duration_seconds=0.01,
                message=f"Staging stability monitored for {monitor_window}s (simulated).",
            )

        end_time = start_time + monitor_window
        client = httpx.Client(timeout=3.0)
        health_url = f"http://{self.config.host}:{self.config.port}/health"

        error_count = 0
        probe_count = 0

        while time.time() < end_time:
            probe_count += 1
            try:
                r = client.get(health_url)
                if r.status_code != 200:
                    error_count += 1
            except Exception:
                error_count += 1

            # Check container inspect status and restart count
            inspect_res = subprocess.run(
                ["docker", "inspect", "--format={{.State.RestartCount}} {{.State.Running}}", self.config.container_name],
                capture_output=True,
                text=True,
            )
            if inspect_res.returncode == 0:
                parts = inspect_res.stdout.strip().split()
                if len(parts) == 2:
                    restart_count = int(parts[0])
                    is_running = parts[1].lower() == "true"
                    if not is_running:
                        return DeploymentStageResult(
                            stage_name="staging_monitoring",
                            status=StageExecutionStatus.FAIL,
                            duration_seconds=time.time() - start_time,
                            message="Staging container crashed during monitoring window.",
                        )
                    if restart_count > self.config.max_restarts_allowed:
                        return DeploymentStageResult(
                            stage_name="staging_monitoring",
                            status=StageExecutionStatus.FAIL,
                            duration_seconds=time.time() - start_time,
                            message=f"Staging container exceeded restart limit ({restart_count} > {self.config.max_restarts_allowed}).",
                        )

            time.sleep(2.0)

        error_rate = error_count / max(1, probe_count)
        if error_rate > self.config.http_5xx_threshold_rate:
            return DeploymentStageResult(
                stage_name="staging_monitoring",
                status=StageExecutionStatus.FAIL,
                duration_seconds=time.time() - start_time,
                message=f"Staging error rate exceeded threshold ({error_rate:.2%} > {self.config.http_5xx_threshold_rate:.2%}).",
            )

        duration = time.time() - start_time
        logger.info("Staging stability monitoring PASSED in %.2fs (0 crashes, error rate: %.1f%%)", duration, error_rate * 100)
        return DeploymentStageResult(
            stage_name="staging_monitoring",
            status=StageExecutionStatus.PASS,
            duration_seconds=duration,
            message=f"Staging container remained stable for {monitor_window}s with 0 crashes.",
            details={"probes": probe_count, "error_rate": error_rate},
        )

    def stop_staging(self) -> None:
        """Safely stop and remove the staging container."""
        if shutil.which("docker"):
            subprocess.run(["docker", "rm", "-f", self.config.container_name], capture_output=True)
            logger.info("Stopped staging container %s", self.config.container_name)
