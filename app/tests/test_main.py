"""
Unit and integration tests for Dimitri Test Application (Phase 5).
"""

import os
import sys
import unittest
from fastapi.testclient import TestClient

# Ensure app package is on path
APP_DIR = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
if APP_DIR not in sys.path:
    sys.path.insert(0, APP_DIR)

from main import app, HEALTH_STATE, APP_HEALTH_STATUS


class TestAppEndpoints(unittest.TestCase):
    def setUp(self):
        # Reset health state before each test
        HEALTH_STATE["is_healthy"] = True
        HEALTH_STATE["degraded_since"] = None
        HEALTH_STATE["failure_reason"] = None
        APP_HEALTH_STATUS.set(1)
        self.client = TestClient(app, raise_server_exceptions=False)

    def test_root_endpoint(self):
        response = self.client.get("/")
        self.assertEqual(response.status_code, 200)
        data = response.json()
        self.assertEqual(data["application"], "Dimitri Test Application")
        self.assertEqual(data["version"], "0.1.0")
        self.assertEqual(data["status"], "operational")

    def test_health_endpoint_healthy(self):
        response = self.client.get("/health")
        self.assertEqual(response.status_code, 200)
        data = response.json()
        self.assertEqual(data["status"], "healthy")

    def test_health_endpoint_unhealthy(self):
        # Inject unhealthy state
        fail_resp = self.client.post(
            "/test/failure",
            json={"mode": "unhealthy", "reason": "Test memory leak"},
        )
        self.assertEqual(fail_resp.status_code, 200)

        # /health must now return 503
        response = self.client.get("/health")
        self.assertEqual(response.status_code, 503)
        data = response.json()
        self.assertEqual(data["status"], "unhealthy")
        self.assertEqual(data["reason"], "Test memory leak")

    def test_health_restoration(self):
        # Degrade first
        self.client.post("/test/failure", json={"mode": "unhealthy"})
        self.assertEqual(self.client.get("/health").status_code, 503)

        # Restore health
        restore_resp = self.client.post("/test/failure", json={"mode": "healthy"})
        self.assertEqual(restore_resp.status_code, 200)
        self.assertEqual(self.client.get("/health").status_code, 200)

    def test_metrics_endpoint(self):
        # Generate some traffic
        self.client.get("/")
        self.client.get("/health")
        response = self.client.get("/metrics")
        self.assertEqual(response.status_code, 200)
        content = response.text
        self.assertIn("dimitri_app_http_requests_total", content)
        self.assertIn("dimitri_app_health_status", content)

    # Phase 5 Error Simulation Tests
    def test_simulated_key_error(self):
        response = self.client.post("/test/error", json={"error_type": "key_error"})
        self.assertEqual(response.status_code, 500)
        # Check error buffer
        buf_resp = self.client.get("/test/errors/last")
        self.assertEqual(buf_resp.status_code, 200)
        data = buf_resp.json()
        self.assertTrue(data["has_error"])
        self.assertEqual(data["error"]["exception_type"], "KeyError")

    def test_simulated_zero_division(self):
        response = self.client.post("/test/error", json={"error_type": "zero_division"})
        self.assertEqual(response.status_code, 500)
        buf_resp = self.client.get("/test/errors/last")
        self.assertEqual(buf_resp.json()["error"]["exception_type"], "ZeroDivisionError")

    def test_simulated_invalid_error_type(self):
        response = self.client.post("/test/error", json={"error_type": "unsupported_unknown_error"})
        self.assertEqual(response.status_code, 400)


if __name__ == "__main__":
    unittest.main()
