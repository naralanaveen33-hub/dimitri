"""
Dimitri — Self-Healing Server (Phase 4)
Narrowly Scoped Container Recovery Helper Microservice

SECURITY DESIGN:
This service provides an isolated security boundary between the Dimitri Agent and the Docker daemon.
The Dimitri Agent NEVER has /var/run/docker.sock mounted.
This helper exposes only predefined, strictly whitelisted actions on predefined container targets.
"""

import logging
import os
import time
from typing import Any, Dict, Set
import docker
from fastapi import FastAPI, HTTPException, status
from pydantic import BaseModel

logging.basicConfig(
    level=os.getenv("LOG_LEVEL", "INFO").upper(),
    format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
)
logger = logging.getLogger("dimitri.recovery_helper")

# Strict, immutable whitelist of authorized restart targets
AUTHORIZED_RESTART_TARGETS: Dict[str, str] = {
    "test-app": "dimitri-test-app",
    "dimitri-test-app": "dimitri-test-app",
}

app = FastAPI(
    title="Dimitri Recovery Helper",
    description="Narrowly scoped recovery interface for safe container restarts.",
    version="0.1.0",
)

# Connect to Docker daemon
try:
    docker_client = docker.from_env()
except Exception as e:
    logger.warning("Could not initialize Docker client at startup: %s", e)
    docker_client = None


class RestartResponse(BaseModel):
    status: str
    service: str
    container_name: str
    timestamp: float
    message: str


@app.get("/health")
def health() -> Dict[str, str]:
    return {"status": "healthy", "service": "recovery-helper"}


@app.post(
    "/services/{service_name}/restart",
    response_model=RestartResponse,
    status_code=status.HTTP_200_OK,
    summary="Safely restart a whitelisted service container",
)
def restart_service(service_name: str) -> RestartResponse:
    """
    Restart the container corresponding to service_name.
    Rejects any service not explicitly in AUTHORIZED_RESTART_TARGETS.
    """
    normalized_service = service_name.strip().lower()

    if normalized_service not in AUTHORIZED_RESTART_TARGETS:
        logger.error(
            "Access Denied: Requested service '%s' is not in authorized restart targets.",
            service_name,
        )
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Service '{service_name}' is not an authorized restart target.",
        )

    target_container_name = AUTHORIZED_RESTART_TARGETS[normalized_service]
    logger.info("Executing safe restart for container: %s", target_container_name)

    global docker_client
    if docker_client is None:
        try:
            docker_client = docker.from_env()
        except Exception as err:
            logger.critical("Docker daemon unreachable: %s", err)
            raise HTTPException(
                status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
                detail=f"Docker daemon connection failed: {err}",
            )

    try:
        container = docker_client.containers.get(target_container_name)
        container.restart(timeout=10)
        logger.info("Container %s successfully restarted.", target_container_name)
        return RestartResponse(
            status="restarted",
            service=normalized_service,
            container_name=target_container_name,
            timestamp=time.time(),
            message=f"Container '{target_container_name}' restarted successfully.",
        )
    except docker.errors.NotFound:
        logger.error("Container '%s' not found.", target_container_name)
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Container '{target_container_name}' not found.",
        )
    except Exception as err:
        logger.error("Failed to restart container '%s': %s", target_container_name, err)
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Container restart operation failed: {err}",
        )


if __name__ == "__main__":
    import uvicorn

    uvicorn.run("main:app", host="0.0.0.0", port=8080, log_level="info")
