"""
Dimitri — Self-Healing Server (Phase 4)
Main Agent Daemon & Telemetry Server
"""

import asyncio
import logging
import os
import signal
import sys
import time
from typing import NoReturn
import uvicorn
from fastapi import FastAPI, Response
from prometheus_client import CONTENT_TYPE_LATEST

from config import config
from incident import IncidentManager
from metrics import get_agent_metrics_exposition
from monitor import HealthMonitor

# Logging configuration
logging.basicConfig(
    level=config.log_level,
    format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
)
logger = logging.getLogger("dimitri.agent")

# FastAPI app for Agent Health and Prometheus Metrics
agent_api = FastAPI(
    title="Dimitri Self-Healing Agent",
    version="0.1.0",
    docs_url=None,
    redoc_url=None,
)


@agent_api.get("/health")
def agent_health():
    return {"status": "healthy", "service": "dimitri-agent", "version": "0.1.0"}


@agent_api.get("/metrics")
def agent_metrics():
    return Response(
        content=get_agent_metrics_exposition(),
        media_type=CONTENT_TYPE_LATEST,
    )


class DimitriAgentService:
    """Autonomous detection and remediation service loop."""

    def __init__(self) -> None:
        self.is_running: bool = False
        self.monitor = HealthMonitor(config)
        self.incident_manager = IncidentManager(config)

    def run_detection_cycle(self) -> None:
        """Single tick of the detection and self-healing loop."""
        try:
            health_result = self.monitor.check_health()
            if not health_result.is_healthy:
                logger.warning(
                    "Service anomaly detected: %s (Source: %s)",
                    health_result.failure_reason,
                    health_result.detection_source,
                )
                self.incident_manager.handle_failure(health_result)
        except Exception as err:
            logger.error("Error during agent detection cycle: %s", err, exc_info=True)

    async def start_loop(self) -> None:
        """Continuous polling loop."""
        self.is_running = True
        logger.info(
            "Dimitri Self-Healing Agent loop started. Polling every %.1fs.",
            config.poll_interval_seconds,
        )
        while self.is_running:
            self.run_detection_cycle()
            await asyncio.sleep(config.poll_interval_seconds)

    def stop(self) -> None:
        logger.info("Stopping Dimitri Self-Healing Agent loop...")
        self.is_running = False


agent_service = DimitriAgentService()


@agent_api.on_event("startup")
async def startup_event():
    asyncio.create_task(agent_service.start_loop())


@agent_api.on_event("shutdown")
def shutdown_event():
    agent_service.stop()


def main() -> None:
    logger.info("Initializing Dimitri Self-Healing Agent (Phase 4)...")
    uvicorn.run(
        agent_api,
        host="0.0.0.0",
        port=config.metrics_port,
        log_level="info",
    )


if __name__ == "__main__":
    main()
