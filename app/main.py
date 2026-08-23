"""
Dimitri — Self-Healing Server (Phase 5)
Test Application with Controlled Error Simulations & Forensic Telemetry
"""

import os
import sys
import time
import traceback
from collections import deque
from typing import Any, Dict, List, Optional
from fastapi import FastAPI, HTTPException, Request, Response, status
from fastapi.responses import JSONResponse
from pydantic import BaseModel
from prometheus_client import (
    CONTENT_TYPE_LATEST,
    CollectorRegistry,
    Counter,
    Gauge,
    generate_latest,
)

# Application metadata
APP_NAME = "Dimitri Test Application"
APP_VERSION = "0.1.0"

# Configuration via environment variables
ENABLE_FAILURE_SIMULATION = (
    os.getenv("ENABLE_FAILURE_SIMULATION", "true").lower() == "true"
)
LOG_LEVEL = os.getenv("LOG_LEVEL", "INFO").upper()

# Internal health state tracking
HEALTH_STATE: Dict[str, Any] = {
    "is_healthy": True,
    "degraded_since": None,
    "failure_reason": None,
}

# Forensic error ring-buffer (stores last 20 errors for Dimitri agent evidence collection)
ERROR_BUFFER: deque = deque(maxlen=20)

# Prometheus Telemetry Registry
APP_REGISTRY = CollectorRegistry()

APP_REQUEST_COUNT = Counter(
    "dimitri_app_http_requests_total",
    "Total count of HTTP requests processed by Dimitri Test Application",
    ["endpoint", "method", "status_code"],
    registry=APP_REGISTRY,
)

APP_HEALTH_STATUS = Gauge(
    "dimitri_app_health_status",
    "Application health status (1 = healthy/operational, 0 = degraded/unhealthy)",
    registry=APP_REGISTRY,
)
APP_HEALTH_STATUS.set(1)

app = FastAPI(
    title=APP_NAME,
    version=APP_VERSION,
    description="Test application workload monitored and diagnosed by Dimitri.",
)


class ErrorSimulationRequest(BaseModel):
    error_type: str


class FailureSimulationRequest(BaseModel):
    mode: str
    reason: Optional[str] = None


@app.middleware("http")
async def track_requests(request: Request, call_next):
    endpoint = request.url.path
    method = request.method
    try:
        response = await call_next(request)
        status_code = response.status_code
        APP_REQUEST_COUNT.labels(
            endpoint=endpoint, method=method, status_code=status_code
        ).inc()
        return response
    except Exception as exc:
        APP_REQUEST_COUNT.labels(
            endpoint=endpoint, method=method, status_code=500
        ).inc()
        # Record into forensic error buffer
        error_record = {
            "timestamp": time.time(),
            "exception_type": exc.__class__.__name__,
            "message": str(exc),
            "traceback": traceback.format_exc(),
            "endpoint": endpoint,
            "method": method,
        }
        ERROR_BUFFER.append(error_record)
        raise exc


@app.get("/", summary="Root application metadata")
def read_root() -> Dict[str, str]:
    return {
        "application": APP_NAME,
        "version": APP_VERSION,
        "status": "operational" if HEALTH_STATE["is_healthy"] else "degraded",
    }


@app.get("/health", summary="Health check endpoint")
def health_check(response: Response) -> Dict[str, Any]:
    if not HEALTH_STATE["is_healthy"]:
        response.status_code = status.HTTP_503_SERVICE_UNAVAILABLE
        degraded_duration = (
            time.time() - HEALTH_STATE["degraded_since"]
            if HEALTH_STATE["degraded_since"]
            else 0.0
        )
        return {
            "status": "unhealthy",
            "application": APP_NAME,
            "version": APP_VERSION,
            "reason": HEALTH_STATE["failure_reason"] or "Simulated internal fault",
            "degraded_for_seconds": round(degraded_duration, 2),
        }

    return {
        "status": "healthy",
        "application": APP_NAME,
        "version": APP_VERSION,
    }


@app.get("/metrics", summary="Prometheus metrics scrape endpoint")
def metrics() -> Response:
    return Response(
        content=generate_latest(APP_REGISTRY),
        media_type=CONTENT_TYPE_LATEST,
    )


# ==============================================================================
# Controlled Error & Failure Simulation (Development / Testing Only)
# ==============================================================================

def execute_simulated_key_error() -> None:
    """Helper function triggering a realistic KeyError."""
    user_account_balances = {"user_101": 150.0, "user_102": 320.50}
    # Unverified key access generates KeyError
    _ = user_account_balances["target_account_id"]


def execute_simulated_type_error() -> None:
    """Helper function triggering a realistic TypeError."""
    base_price = 100
    tax_rate = "0.05"
    # Adding integer to string generates TypeError
    _ = base_price + tax_rate


def execute_simulated_value_error() -> None:
    """Helper function triggering a realistic ValueError."""
    raw_port_input = "port_eight_thousand"
    _ = int(raw_port_input)


def execute_simulated_zero_division() -> None:
    """Helper function triggering a realistic ZeroDivisionError."""
    total_metrics_sum = 500
    active_worker_count = 0
    _ = total_metrics_sum / active_worker_count


def execute_simulated_attribute_error() -> None:
    """Helper function triggering a realistic AttributeError."""
    cached_session: Optional[Dict[str, Any]] = None
    _ = cached_session.get_token()  # type: ignore


def execute_simulated_index_error() -> None:
    """Helper function triggering a realistic IndexError."""
    cluster_nodes: List[str] = []
    _ = cluster_nodes[0]


def execute_simulated_runtime_error() -> None:
    """Helper function triggering a realistic RuntimeError."""
    raise RuntimeError("Critical worker thread state lock violation")


@app.post("/test/error", summary="Simulate controlled application exceptions (Phase 5)")
def trigger_code_error(req: ErrorSimulationRequest) -> Dict[str, Any]:
    if not ENABLE_FAILURE_SIMULATION:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Failure and error simulation endpoints are disabled in this environment.",
        )

    error_type = req.error_type.strip().lower()

    if error_type == "key_error":
        execute_simulated_key_error()
    elif error_type == "type_error":
        execute_simulated_type_error()
    elif error_type == "value_error":
        execute_simulated_value_error()
    elif error_type == "zero_division":
        execute_simulated_zero_division()
    elif error_type == "attribute_error":
        execute_simulated_attribute_error()
    elif error_type == "index_error":
        execute_simulated_index_error()
    elif error_type == "runtime_error":
        execute_simulated_runtime_error()
    else:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Unsupported simulation error_type: '{req.error_type}'.",
        )

    return {"status": "success", "message": f"Executed {error_type}"}


@app.get("/test/errors/last", summary="Fetch forensic application error log buffer")
def get_last_error() -> Dict[str, Any]:
    if not ENABLE_FAILURE_SIMULATION:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Error buffer inspection is disabled in this environment.",
        )

    if not ERROR_BUFFER:
        return {"has_error": False, "error": None}

    return {"has_error": True, "error": ERROR_BUFFER[-1]}


@app.post("/test/failure", summary="Simulate infrastructure service failures")
def trigger_failure(req: FailureSimulationRequest) -> Dict[str, Any]:
    if not ENABLE_FAILURE_SIMULATION:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Failure simulation is disabled in this environment.",
        )

    mode = req.mode.strip().lower()
    if mode == "unhealthy":
        HEALTH_STATE["is_healthy"] = False
        HEALTH_STATE["degraded_since"] = time.time()
        HEALTH_STATE["failure_reason"] = req.reason or "Simulated service degradation"
        APP_HEALTH_STATUS.set(0)
        return {
            "status": "simulated_failure_activated",
            "mode": "unhealthy",
            "message": "Application health status set to unhealthy (HTTP 503).",
        }
    elif mode == "healthy":
        HEALTH_STATE["is_healthy"] = True
        HEALTH_STATE["degraded_since"] = None
        HEALTH_STATE["failure_reason"] = None
        APP_HEALTH_STATUS.set(1)
        return {
            "status": "simulated_health_restored",
            "mode": "healthy",
            "message": "Application health status restored to healthy (HTTP 200).",
        }
    elif mode == "crash":
        HEALTH_STATE["is_healthy"] = False
        HEALTH_STATE["degraded_since"] = time.time()
        HEALTH_STATE["failure_reason"] = "Process terminated unexpectedly"
        APP_HEALTH_STATUS.set(0)
        sys.exit(1)
    else:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Invalid simulation mode '{req.mode}'. Supported modes: healthy, unhealthy, crash.",
        )


if __name__ == "__main__":
    import uvicorn

    port = int(os.getenv("APP_PORT", "8000"))
    uvicorn.run("main:app", host="0.0.0.0", port=port, log_level="info")
