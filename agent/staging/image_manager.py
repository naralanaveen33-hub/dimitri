"""
Dimitri — Self-Healing Server (Phase 8)
Immutable Image Versioning & Known-Good Registry Manager
"""

import json
import logging
import os
import re
import shutil
import subprocess
import time
from typing import Optional
from staging.models import DeploymentStageResult, ImageMetadata, StageExecutionStatus

logger = logging.getLogger("dimitri.staging.image")

ALLOWED_IMAGE_PREFIXES = [
    "dimitri-app:",
    "dimitri-test-app:",
    "dimitri-repair-",
]

IMAGE_TAG_REGEX = re.compile(r"^[a-zA-Z0-9_\-\.\:]+$")


class ImageSecurityError(Exception):
    """Raised when an unapproved image tag, command injection, or unauthorized name is detected."""
    pass


class ImageManager:
    """Safely builds, tags, tracks, and manages immutable Docker images and known-good versions."""

    def __init__(self, registry_file_path: Optional[str] = None) -> None:
        default_registry = registry_file_path or os.path.join(
            os.path.dirname(__file__), "..", "data", "known_good_registry.json"
        )
        self.registry_file = os.path.realpath(default_registry)
        os.makedirs(os.path.dirname(self.registry_file), exist_ok=True)
        self._initialize_registry()

    def _initialize_registry(self) -> None:
        """Initialize known-good registry if not already present."""
        if not os.path.exists(self.registry_file):
            default_meta = ImageMetadata(
                image_tag="dimitri-test-app:latest",
                image_id="sha256:baseline-known-good",
                git_commit="HEAD",
                incident_id="INIT-BASELINE",
                is_known_good=True,
            )
            self.set_known_good_image(default_meta)

    def validate_image_tag(self, image_tag: str) -> None:
        """Enforce strict image allowlist and syntax validation."""
        if not image_tag or not IMAGE_TAG_REGEX.match(image_tag):
            msg = f"Security Violation: Invalid image tag syntax '{image_tag}'."
            logger.critical(msg)
            raise ImageSecurityError(msg)

        is_allowed = any(image_tag.startswith(prefix) for prefix in ALLOWED_IMAGE_PREFIXES)
        if not is_allowed:
            msg = f"Security Violation: Image '{image_tag}' is not in the approved whitelist ({ALLOWED_IMAGE_PREFIXES})."
            logger.critical(msg)
            raise ImageSecurityError(msg)

    def get_known_good_image(self) -> ImageMetadata:
        """Retrieve the current known-good image metadata."""
        if os.path.exists(self.registry_file):
            try:
                with open(self.registry_file, "r", encoding="utf-8") as f:
                    data = json.load(f)
                    return ImageMetadata(**data)
            except Exception as exc:
                logger.error("Failed to load known-good registry: %s; using baseline default.", exc)

        return ImageMetadata(
            image_tag="dimitri-test-app:latest",
            image_id="sha256:baseline-fallback",
            git_commit="HEAD",
            incident_id="BASELINE-FALLBACK",
            is_known_good=True,
        )

    def set_known_good_image(self, metadata: ImageMetadata) -> None:
        """Persist a new known-good image metadata record."""
        self.validate_image_tag(metadata.image_tag)
        metadata.is_known_good = True
        with open(self.registry_file, "w", encoding="utf-8") as f:
            json.dump(metadata.model_dump(), f, indent=2)
        logger.info("Updated Known-Good Staging Image: %s (Commit: %s)", metadata.image_tag, metadata.git_commit[:8])

    def generate_candidate_tag(self, incident_id: str, git_commit: str) -> str:
        """Construct immutable candidate image tag."""
        clean_id = incident_id.lower().replace("_", "-").replace(" ", "-")
        commit_short = git_commit[:8] if git_commit else "local"
        tag = f"dimitri-app:repair-{clean_id}-{commit_short}"
        self.validate_image_tag(tag)
        return tag

    def build_candidate_image(
        self,
        workspace_path: str,
        incident_id: str,
        git_commit: str,
        timeout_seconds: float = 600.0,
    ) -> tuple[DeploymentStageResult, Optional[ImageMetadata]]:
        """Build and register an immutable candidate Docker image."""
        start_time = time.time()
        image_tag = self.generate_candidate_tag(incident_id, git_commit)

        logger.info("Building immutable candidate image %s in %s", image_tag, workspace_path)

        if not shutil.which("docker"):
            logger.info("Docker binary not available; simulating candidate build.")
            meta = ImageMetadata(
                image_tag=image_tag,
                image_id=f"sha256:simulated-{git_commit[:8]}",
                git_commit=git_commit,
                incident_id=incident_id,
            )
            return (
                DeploymentStageResult(
                    stage_name="build_candidate_image",
                    status=StageExecutionStatus.PASS,
                    duration_seconds=0.01,
                    message=f"Candidate image {image_tag} built (simulated).",
                    details={"image_tag": image_tag, "image_id": meta.image_id},
                ),
                meta,
            )

        app_dir = os.path.join(workspace_path, "app") if os.path.exists(os.path.join(workspace_path, "app")) else workspace_path
        dockerfile_path = os.path.join(app_dir, "Dockerfile")
        if not os.path.exists(dockerfile_path):
            dockerfile_path = os.path.join(workspace_path, "Dockerfile")

        if not os.path.exists(dockerfile_path):
            msg = f"Dockerfile not found in workspace '{workspace_path}'."
            logger.error(msg)
            return (
                DeploymentStageResult(
                    stage_name="build_candidate_image",
                    status=StageExecutionStatus.FAIL,
                    duration_seconds=time.time() - start_time,
                    message=msg,
                ),
                None,
            )

        cmd = [
            "docker", "build",
            "-t", image_tag,
            "-f", dockerfile_path,
            app_dir,
        ]

        try:
            res = subprocess.run(
                cmd,
                cwd=workspace_path,
                capture_output=True,
                text=True,
                timeout=timeout_seconds,
            )
            duration = time.time() - start_time

            if res.returncode == 0:
                # Inspect built image ID
                inspect_res = subprocess.run(
                    ["docker", "inspect", "--format={{.Id}}", image_tag],
                    capture_output=True,
                    text=True,
                )
                image_id = inspect_res.stdout.strip()
                logger.info("Successfully built candidate image %s (ID: %s)", image_tag, image_id[:12])

                metadata = ImageMetadata(
                    image_tag=image_tag,
                    image_id=image_id,
                    git_commit=git_commit,
                    incident_id=incident_id,
                )
                return (
                    DeploymentStageResult(
                        stage_name="build_candidate_image",
                        status=StageExecutionStatus.PASS,
                        duration_seconds=duration,
                        message=f"Candidate image {image_tag} built successfully.",
                        details={"image_tag": image_tag, "image_id": image_id},
                    ),
                    metadata,
                )
            else:
                err_msg = res.stderr.strip() or res.stdout.strip()
                logger.error("Docker build failed for %s: %s", image_tag, err_msg)
                return (
                    DeploymentStageResult(
                        stage_name="build_candidate_image",
                        status=StageExecutionStatus.FAIL,
                        duration_seconds=duration,
                        message=f"Docker build failed: {err_msg[:200]}",
                        details={"stderr": err_msg},
                    ),
                    None,
                )

        except subprocess.TimeoutExpired:
            return (
                DeploymentStageResult(
                    stage_name="build_candidate_image",
                    status=StageExecutionStatus.TIMEOUT,
                    duration_seconds=time.time() - start_time,
                    message=f"Docker build timed out after {timeout_seconds}s.",
                ),
                None,
            )
        except Exception as exc:
            return (
                DeploymentStageResult(
                    stage_name="build_candidate_image",
                    status=StageExecutionStatus.FAIL,
                    duration_seconds=time.time() - start_time,
                    message=f"Unexpected error building image: {exc}",
                ),
                None,
            )
