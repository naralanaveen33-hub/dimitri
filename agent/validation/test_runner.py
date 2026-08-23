"""
Dimitri — Self-Healing Server (Phase 7)
Isolated Test Runner & Test-Integrity Verifier
"""

import logging
import os
import subprocess
import sys
import time
from typing import Optional, Tuple
from validation.models import BaselineSnapshot, StageResult, StageStatus

logger = logging.getLogger("dimitri.validation.test_runner")


class TestRunner:
    """Executes unit and integration test suites in isolated sandboxes with regression guards."""

    def __init__(self, python_executable: Optional[str] = None) -> None:
        self.python_bin = python_executable or sys.executable

    def capture_baseline(self, baseline_dir: str) -> BaselineSnapshot:
        """Capture test suite count and Git commit baseline."""
        test_count = self._count_test_methods(baseline_dir)
        return BaselineSnapshot(
            git_commit="HEAD",
            app_version="0.1.0",
            unit_test_count=test_count,
            health_status="OPERATIONAL",
            captured_at=time.time(),
        )

    def _count_test_methods(self, workspace_path: str) -> int:
        """Count total test functions/methods in app/tests directory."""
        tests_dir = os.path.join(workspace_path, "app", "tests")
        if not os.path.exists(tests_dir):
            tests_dir = os.path.join(workspace_path, "tests")

        count = 0
        if not os.path.exists(tests_dir):
            return count

        for root, _, files in os.walk(tests_dir):
            for f in files:
                if f.startswith("test_") and f.endswith(".py"):
                    with open(os.path.join(root, f), "r", encoding="utf-8", errors="replace") as file:
                        for line in file:
                            trimmed = line.strip()
                            if trimmed.startswith("def test_"):
                                count += 1
        return count

    def run_unit_tests(
        self,
        workspace_path: str,
        baseline: Optional[BaselineSnapshot] = None,
        timeout_seconds: float = 300.0,
    ) -> StageResult:
        """Run unit tests and verify test suite integrity against baseline."""
        start_time = time.time()
        logger.info("Running unit test suite in %s (Timeout: %.0fs)", workspace_path, timeout_seconds)

        current_test_count = self._count_test_methods(workspace_path)

        # Anti-Cheating Check: Test deletion detection
        if baseline and baseline.unit_test_count > 0:
            if current_test_count < baseline.unit_test_count:
                msg = f"Test Deletion Detected: Unit test count dropped from {baseline.unit_test_count} to {current_test_count}."
                logger.error(msg)
                return StageResult(
                    stage_name="unit_tests",
                    status=StageStatus.FAIL,
                    duration_seconds=time.time() - start_time,
                    message=msg,
                    details={"baseline_tests": baseline.unit_test_count, "current_tests": current_test_count},
                )

        # Locate app directory and tests directory
        app_dir = os.path.join(workspace_path, "app") if os.path.exists(os.path.join(workspace_path, "app")) else workspace_path
        app_tests_dir = os.path.join(app_dir, "tests")
        search_dir = "tests" if os.path.exists(app_tests_dir) else "."

        if not os.path.exists(app_tests_dir) and not os.path.exists(os.path.join(workspace_path, "tests")):
            return StageResult(
                stage_name="unit_tests",
                status=StageStatus.PASS,
                duration_seconds=time.time() - start_time,
                message="No unit test directory found to execute.",
                details={"executed_tests": 0},
            )

        cmd = [
            self.python_bin,
            "-m", "unittest", "discover",
            "-s", search_dir,
            "-p", "test_*.py",
            "-v",
        ]

        env = os.environ.copy()
        env["PYTHONPATH"] = app_dir

        try:
            res = subprocess.run(
                cmd,
                cwd=app_dir,
                env=env,
                capture_output=True,
                text=True,
                timeout=timeout_seconds,
            )
            duration = time.time() - start_time

            if res.returncode == 0:
                logger.info("Unit tests PASSED in %.2fs (%d test methods)", duration, current_test_count)
                return StageResult(
                    stage_name="unit_tests",
                    status=StageStatus.PASS,
                    duration_seconds=duration,
                    message=f"All {current_test_count} unit tests passed successfully.",
                    details={"output": res.stderr[-500:], "test_count": current_test_count},
                )
            else:
                err_summary = res.stderr[-800:].strip() or res.stdout[-800:].strip()
                logger.warning("Unit tests FAILED (Exit %d): %s", res.returncode, err_summary)
                return StageResult(
                    stage_name="unit_tests",
                    status=StageStatus.FAIL,
                    duration_seconds=duration,
                    message=f"Unit test execution failed (Exit {res.returncode})",
                    details={"stderr": err_summary, "stdout": res.stdout[-500:]},
                )

        except subprocess.TimeoutExpired:
            duration = time.time() - start_time
            logger.error("Unit tests TIMED OUT after %.0fs", timeout_seconds)
            return StageResult(
                stage_name="unit_tests",
                status=StageStatus.TIMEOUT,
                duration_seconds=duration,
                message=f"Unit tests timed out after {timeout_seconds}s.",
            )

    def run_integration_tests(
        self,
        workspace_path: str,
        timeout_seconds: float = 300.0,
    ) -> StageResult:
        """Run integration tests verifying core FastAPI endpoints and health logic."""
        start_time = time.time()
        logger.info("Running integration test verification in %s", workspace_path)

        app_dir = os.path.join(workspace_path, "app") if os.path.exists(os.path.join(workspace_path, "app")) else workspace_path

        inline_script = """
import sys, os
sys.path.insert(0, os.path.abspath('.'))
from fastapi.testclient import TestClient
from main import app

client = TestClient(app)
r = client.get('/')
assert r.status_code == 200, f"Root returned {r.status_code}"
assert "Dimitri" in r.json().get("application", ""), "Invalid root response"

r = client.get('/health')
assert r.status_code == 200, f"/health returned {r.status_code}"
assert r.json().get("status") == "healthy", "App is not healthy"

r = client.get('/metrics')
assert r.status_code == 200, f"/metrics returned {r.status_code}"
print("INTEGRATION_OK")
"""
        cmd = [self.python_bin, "-c", inline_script]
        env = os.environ.copy()
        env["PYTHONPATH"] = app_dir

        try:
            res = subprocess.run(
                cmd,
                cwd=app_dir,
                env=env,
                capture_output=True,
                text=True,
                timeout=timeout_seconds,
            )
            duration = time.time() - start_time

            if res.returncode == 0 and "INTEGRATION_OK" in res.stdout:
                logger.info("Integration tests PASSED in %.2fs", duration)
                return StageResult(
                    stage_name="integration_tests",
                    status=StageStatus.PASS,
                    duration_seconds=duration,
                    message="Integration endpoints (/, /health, /metrics) responded with 200 OK.",
                )
            else:
                err_msg = res.stderr.strip() or res.stdout.strip()
                logger.warning("Integration tests FAILED: %s", err_msg)
                return StageResult(
                    stage_name="integration_tests",
                    status=StageStatus.FAIL,
                    duration_seconds=duration,
                    message=f"Integration verification failed: {err_msg[:200]}",
                    details={"stderr": err_msg},
                )
        except subprocess.TimeoutExpired:
            return StageResult(
                stage_name="integration_tests",
                status=StageStatus.TIMEOUT,
                duration_seconds=time.time() - start_time,
                message=f"Integration tests timed out after {timeout_seconds}s.",
            )
