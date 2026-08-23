"""
Unit and integration tests for Dimitri Test Application (Phase 2 & Phase 3).
"""

import os
import sys
import unittest
from unittest.mock import patch

from fastapi.testclient import TestClient

# Ensure app directory is on path
APP_DIR = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
if APP_DIR not in sys.path:
    sys.path.insert(0, APP_DIR)

from main import (  # noqa: E402
    APP_HEALTH_GAUGE,
    METRICS_REGISTRY,
    app,
    app_state,
    is_failure_simulation_enabled,
)


class TestMainApplication(unittest.TestCase):
    """Test suite for FastAPI application endpoints and Prometheus metrics."""

    def setUp(self):
        """Reset application state before each test."""
        app_state.reset_health()
        self.client = TestClient(app)

    def tearDown(self):
        """Ensure clean state after each test."""
        app_state.reset_health()

    def test_root_endpoint(self):
        """Test GET / returns 200 and expected metadata."""
        response = self.client.get("/")
        self.assertEqual(response.status_code, 200)
        data = response.json()
        self.assertEqual(data["application"], "Dimitri Test Application")
        self.assertEqual(data["version"], "0.1.0")
        self.assertEqual(data["status"], "running")
        self.assertIn("uptime_seconds", data)
        self.assertIsInstance(data["uptime_seconds"], (int, float))

    def test_health_endpoint_healthy(self):
        """Test GET /health returns 200 when application is healthy."""
        response = self.client.get("/health")
        self.assertEqual(response.status_code, 200)
        data = response.json()
        self.assertEqual(data["status"], "healthy")
        self.assertEqual(data["application"], "Dimitri Test Application")
        self.assertEqual(data["version"], "0.1.0")

    def test_metrics_endpoint(self):
        """Test GET /metrics exposes Prometheus metrics."""
        # Make a request to generate traffic metrics
        self.client.get("/")
        response = self.client.get("/metrics")
        self.assertEqual(response.status_code, 200)
        content = response.text
        self.assertIn("dimitri_app_health_status", content)
        self.assertIn("dimitri_app_uptime_seconds", content)
        self.assertIn("dimitri_app_http_requests_total", content)
        self.assertIn("dimitri_app_http_request_duration_seconds", content)

    def test_failure_simulation_unhealthy_and_recover(self):
        """Test transitioning health status and metrics via POST /test/failure."""
        # 1. Trigger unhealthy
        fail_resp = self.client.post(
            "/test/failure",
            json={"mode": "unhealthy", "reason": "Simulated disk latency"},
        )
        self.assertEqual(fail_resp.status_code, 200)
        self.assertEqual(fail_resp.json()["status"], "simulated_failure_activated")

        # Verify gauge metric is 0
        metrics_resp = self.client.get("/metrics")
        self.assertIn("dimitri_app_health_status 0.0", metrics_resp.text)

        # 2. Check /health returns 503
        health_resp = self.client.get("/health")
        self.assertEqual(health_resp.status_code, 503)
        health_data = health_resp.json()
        self.assertEqual(health_data["status"], "unhealthy")
        self.assertEqual(health_data["reason"], "Simulated disk latency")
        self.assertIn("degraded_for_seconds", health_data)

        # 3. Trigger recover
        recover_resp = self.client.post(
            "/test/failure",
            json={"mode": "recover"},
        )
        self.assertEqual(recover_resp.status_code, 200)
        self.assertEqual(recover_resp.json()["status"], "healthy_restored")

        # Verify gauge metric returned to 1
        metrics_resp_restored = self.client.get("/metrics")
        self.assertIn("dimitri_app_health_status 1.0", metrics_resp_restored.text)

        # 4. Verify /health is 200 again
        restored_resp = self.client.get("/health")
        self.assertEqual(restored_resp.status_code, 200)
        self.assertEqual(restored_resp.json()["status"], "healthy")

    def test_failure_simulation_crash_mode(self):
        """Test POST /test/failure with mode=crash schedules termination."""
        with patch("asyncio.create_task") as mock_task:
            response = self.client.post(
                "/test/failure",
                json={"mode": "crash", "reason": "Fatal crash simulation"},
            )
            self.assertEqual(response.status_code, 200)
            data = response.json()
            self.assertEqual(data["status"], "crash_scheduled")
            self.assertEqual(data["mode"], "crash")
            mock_task.assert_called_once()

    def test_failure_simulation_disabled_security_gate(self):
        """Test that /test/failure returns 403 Forbidden when simulation is disabled."""
        with patch.dict(os.environ, {"ENABLE_FAILURE_SIMULATION": "false"}):
            self.assertFalse(is_failure_simulation_enabled())
            response = self.client.post(
                "/test/failure",
                json={"mode": "unhealthy"},
            )
            self.assertEqual(response.status_code, 403)
            self.assertIn("disabled", response.json()["detail"])

    def test_failure_simulation_invalid_payload(self):
        """Test validation on invalid failure mode."""
        response = self.client.post(
            "/test/failure",
            json={"mode": "unknown_invalid_mode"},
        )
        self.assertEqual(response.status_code, 422)

    def test_failure_simulation_empty_body(self):
        """Test validation on empty body."""
        response = self.client.post("/test/failure", json={})
        self.assertEqual(response.status_code, 422)


if __name__ == "__main__":
    unittest.main()
