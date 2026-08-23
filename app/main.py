"""
Dimitri — Self-Healing Server (Phase 3)
Test Application with Prometheus Observability

This application serves as a controlled, containerized workload for Dimitri's
monitoring, failure detection, and automatic recovery systems.
"""

import asyncio
import logging
import os
import sys
import time
from enum import Enum
from typing import Any, Callable, Dict, Optional

from fastapi import FastAPI, HTTPException, Request, Response, status
from pydantic import BaseModel, Field
from prometheus_client import (
    CONTENT_TYPE_LATEST,
    CollectorRegistry,
    Counter,
    Gauge,
    Histogram,
    generate_latest,
)

# Application Metadata
APP_NAME = "Dimitri Test Application"
APP_VERSION = "0.1.0"
START_TIME = time.time()

# Setup structured logging
logging.basicConfig(
    level=os.getenv("LOG_LEVEL", "INFO").upper(),
    format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
)
logger = logging.getLogger("dimitri.app")

# Prometheus Metrics Registry
METRICS_REGISTRY = CollectorRegistry()

APP_HEALTH_GAUGE = Gauge(
    "dimitri_app_health_status",
    "Application health status (1 = healthy, 0 = unhealthy/degraded)",
    registry=METRICS_REGISTRY,
)
APP_HEALTH_GAUGE.set(1)

APP_UPTIME_GAUGE = Gauge(
    "dimitri_app_uptime_seconds",
    "Application process uptime in seconds",
    registry=METRICS_REGISTRY,
)

REQUEST_COUNTER = Counter(
    "dimitri_app_http_requests_total",
    "Total count of HTTP requests handled by the test application",
    ["method", "endpoint", "status_code"],
    registry=METRICS_REGISTRY,
)

REQUEST_LATENCY = Histogram(
    "dimitri_app_http_request_duration_seconds",
    "HTTP request latency in seconds",
    ["method", "endpoint"],
    registry=METRICS_REGISTRY,
    buckets=(0.005, 0.01, 0.025, 0.05, 0.075, 0.1, 0.25, 0.5, 1.0, 2.5, 5.0),
)


# Runtime state container
class ApplicationState:
    def __init__(self) -> None:
        self.is_healthy: bool = True
        self.failure_reason: Optional[str] = None
        self.failure_mode: Optional[str] = None
        self.failure_triggered_at: Optional[float] = None
        APP_HEALTH_GAUGE.set(1)

    def reset_health(self) -> None:
        self.is_healthy = True
        self.failure_reason = None
        self.failure_mode = None
        self.failure_triggered_at = None
        APP_HEALTH_GAUGE.set(1)

    def trigger_unhealthy(self, reason: str = "Simulated service degradation") -> None:
        self.is_healthy = False
        self.failure_reason = reason
        self.failure_mode = "unhealthy"
        self.failure_triggered_at = time.time()
        APP_HEALTH_GAUGE.set(0)


app_state = ApplicationState()

app = FastAPI(
    title=APP_NAME,
    version=APP_VERSION,
    description="Minimal test workload with Prometheus metrics for Dimitri self-healing validation.",
    docs_url="/docs",
    redoc_url=None,
)


@app.middleware("http")
async def metrics_middleware(request: Request, call_next: Callable) -> Response:
    """Track request count and latency for Prometheus metrics."""
    endpoint = request.url.path
    method = request.method
    start_time = time.time()

    # Process request
    try:
        response = await call_next(request)
        status_code = str(response.status_code)
    except Exception as exc:
        status_code = "500"
        REQUEST_COUNTER.labels(
            method=method, endpoint=endpoint, status_code=status_code
        ).inc()
        duration = time.time() - start_time
        REQUEST_LATENCY.labels(method=method, endpoint=endpoint).observe(duration)
        raise exc

    duration = time.time() - start_time
    REQUEST_COUNTER.labels(
        method=method, endpoint=endpoint, status_code=status_code
    ).inc()
    REQUEST_LATENCY.labels(method=method, endpoint=endpoint).observe(duration)
    return response


class FailureMode(str, Enum):
    UNHEALTHY = "unhealthy"
    HEALTHY = "healthy"
    RECOVER = "recover"
    CRASH = "crash"


class FailureSimulationRequest(BaseModel):
    mode: FailureMode = Field(
        ...,
        description="Failure simulation action: 'unhealthy' (returns HTTP 503 on /health), 'healthy'/'recover' (restores health), or 'crash' (terminates process).",
    )
    reason: Optional[str] = Field(
        default=None,
        max_length=256,
        description="Optional diagnostic reason explaining the simulated failure.",
    )


def is_failure_simulation_enabled() -> bool:
    """Check if the failure simulation endpoint is permitted in this environment."""
    val = os.getenv("ENABLE_FAILURE_SIMULATION", "true").strip().lower()
    return val in ("1", "true", "yes", "on", "enabled")


@app.get(
    "/",
    tags=["Root"],
    summary="Application root endpoint",
    response_description="Application metadata and run status",
)
async def root() -> Dict[str, Any]:
    """Return application identity, version, and basic running status."""
    return {
        "application": APP_NAME,
        "version": APP_VERSION,
        "status": "running",
        "uptime_seconds": round(time.time() - START_TIME, 2),
    }


@app.get(
    "/health",
    tags=["Health"],
    summary="Health check probe endpoint",
    responses={
        200: {"description": "Application is healthy and functioning properly."},
        503: {"description": "Application is in an unhealthy / degraded state."},
    },
)
async def health(response: Response) -> Dict[str, Any]:
    """
    Health check endpoint utilized by Docker healthchecks, load balancers,
    and the Dimitri monitoring subsystem.
    """
    if not app_state.is_healthy:
        response.status_code = status.HTTP_503_SERVICE_UNAVAILABLE
        logger.warning(
            "Healthcheck probe failed: Application state is unhealthy (Reason: %s)",
            app_state.failure_reason,
        )
        return {
            "status": "unhealthy",
            "application": APP_NAME,
            "version": APP_VERSION,
            "reason": app_state.failure_reason or "Service unavailable",
            "degraded_for_seconds": (
                round(time.time() - (app_state.failure_triggered_at or time.time()), 2)
            ),
        }

    return {
        "status": "healthy",
        "application": APP_NAME,
        "version": APP_VERSION,
    }


@app.get(
    "/metrics",
    tags=["Observability"],
    summary="Prometheus exposition metrics endpoint",
    response_description="Prometheus text formatted metrics",
)
async def metrics() -> Response:
    """Expose Prometheus formatted metrics for scrapers."""
    APP_UPTIME_GAUGE.set(time.time() - START_TIME)
    data = generate_latest(METRICS_REGISTRY)
    return Response(content=data, media_type=CONTENT_TYPE_LATEST)


@app.post(
    "/test/failure",
    tags=["Testing & Diagnostics"],
    summary="Simulate controlled application failure (Development Only)",
    responses={
        200: {"description": "Failure simulation mode applied successfully."},
        403: {"description": "Failure simulation is disabled in this environment."},
        400: {"description": "Invalid failure simulation request."},
    },
)
async def simulate_failure(payload: FailureSimulationRequest) -> Dict[str, Any]:
    """
    Controlled development-only endpoint to simulate failure conditions.
    
    WARNING:
    This endpoint is strictly for development and verification of Dimitri's
    remediation capabilities. It MUST NOT be exposed to untrusted networks.
    """
    if not is_failure_simulation_enabled():
        logger.error("Attempted to access /test/failure while simulation is disabled.")
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Failure simulation endpoint is disabled in this environment.",
        )

    mode = payload.mode
    reason = payload.reason or "Simulated test condition"

    if mode == FailureMode.UNHEALTHY:
        app_state.trigger_unhealthy(reason=reason)
        logger.warning("Simulated failure activated: mode=%s, reason=%s", mode.value, reason)
        return {
            "status": "simulated_failure_activated",
            "mode": mode.value,
            "message": "Application health status set to unhealthy (HTTP 503).",
        }

    elif mode in (FailureMode.HEALTHY, FailureMode.RECOVER):
        app_state.reset_health()
        logger.info("Application health restored manually via test endpoint.")
        return {
            "status": "healthy_restored",
            "mode": mode.value,
            "message": "Application health status restored to healthy (HTTP 200).",
        }

    elif mode == FailureMode.CRASH:
        logger.critical("Simulated crash requested. Application process terminating in 200ms.")

        async def delayed_crash() -> None:
            await asyncio.sleep(0.2)
            os._exit(1)

        asyncio.create_task(delayed_crash())
        return {
            "status": "crash_scheduled",
            "mode": mode.value,
            "message": "Application process will exit with code 1 shortly.",
        }

    raise HTTPException(
        status_code=status.HTTP_400_BAD_REQUEST,
        detail=f"Unsupported failure mode: {mode}",
    )


if __name__ == "__main__":
    import uvicorn

    port = int(os.getenv("APP_PORT", "8000"))
    uvicorn.run("main:app", host="0.0.0.0", port=port, log_level="info")
