"""
Dimitri — Self-Healing Server (Phase 7)
Patch Validation Pipeline & Execution Orchestrator
"""

import logging
import os
import time
from typing import Optional

from patching.git_manager import GitWorkspaceManager
from patching.models import CodePatchProposal
from validation.models import (
    BaselineSnapshot,
    PatchValidationReport,
    StageResult,
    StageStatus,
    ValidationVerdict,
)
from validation.regression_verifier import BugFixRegressionVerifier
from validation.sandbox_runner import DockerSandboxManager
from validation.static_check import StaticValidator
from validation.test_runner import TestRunner

logger = logging.getLogger("dimitri.validation.pipeline")


class PatchValidationPipeline:
    """Coordinates the comprehensive 7-stage patch verification and sandbox lifecycle."""

    def __init__(
        self,
        static_validator: Optional[StaticValidator] = None,
        test_runner: Optional[TestRunner] = None,
        regression_verifier: Optional[BugFixRegressionVerifier] = None,
        sandbox_manager: Optional[DockerSandboxManager] = None,
        git_manager: Optional[GitWorkspaceManager] = None,
        enable_docker_sandbox: bool = True,
    ) -> None:
        self.static_validator = static_validator or StaticValidator()
        self.test_runner = test_runner or TestRunner()
        self.regression_verifier = regression_verifier or BugFixRegressionVerifier()
        self.sandbox_manager = sandbox_manager or DockerSandboxManager()
        self.git_manager = git_manager or GitWorkspaceManager()
        self.enable_docker_sandbox = enable_docker_sandbox

    def validate_patch(
        self,
        incident_id: str,
        patch: CodePatchProposal,
        base_source_dir: Optional[str] = None,
        exception_type: str = "KeyError",
        branch_name: Optional[str] = None,
        commit_sha: Optional[str] = None,
        app_source_dir: Optional[str] = None,
    ) -> PatchValidationReport:
        target_base_dir = app_source_dir or base_source_dir or "/app_source"
        """
        Execute full validation pipeline:
        1. Capture Baseline
        2. Create Isolated Workspace
        3. Static AST & Security Check
        4. Unit Tests & Anti-Deletion Check
        5. Integration Endpoint Tests
        6. Targeted Bug Fix Regression Verifier
        7. Docker Sandbox Image Build
        8. Ephemeral Sandbox Container Healthcheck
        9. Cleanup & Report Formulation
        """
        logger.info("Starting automated patch validation for incident %s (%s)", incident_id, patch.patch_id)
        start_time = time.time()

        baseline_snapshot = self.test_runner.capture_baseline(target_base_dir)

        report = PatchValidationReport(
            incident_id=incident_id,
            patch_id=patch.patch_id,
            patch_branch=branch_name or f"fix/incident-{incident_id}",
            patch_commit=commit_sha or "HEAD",
            baseline_commit=baseline_snapshot.git_commit,
            baseline_snapshot=baseline_snapshot,
        )

        workspace = None
        try:
            # 1. Create Isolated Workspace
            workspace = self.git_manager.create_isolated_workspace(incident_id)
            applied_sha = self.git_manager.apply_patch_and_commit(workspace, patch)
            report.patch_commit = applied_sha
            report.patch_branch = workspace.branch_name

            # 2. Stage 1: Static AST & Security Check
            static_res = self.static_validator.run_static_validation(workspace.workspace_path)
            report.static_validation = static_res.status
            report.security_scan = static_res.status
            report.add_stage_result(static_res)
            if static_res.status != StageStatus.PASS:
                report.result = ValidationVerdict.PATCH_REJECTED
                return report

            # 3. Stage 2: Unit Tests (with test deletion detection)
            unit_res = self.test_runner.run_unit_tests(workspace.workspace_path, baseline=baseline_snapshot)
            report.unit_tests = unit_res.status
            report.add_stage_result(unit_res)
            if unit_res.status != StageStatus.PASS:
                report.result = ValidationVerdict.PATCH_REJECTED
                return report

            # 4. Stage 3: Integration Tests
            integration_res = self.test_runner.run_integration_tests(workspace.workspace_path)
            report.integration_tests = integration_res.status
            report.add_stage_result(integration_res)
            if integration_res.status != StageStatus.PASS:
                report.result = ValidationVerdict.PATCH_REJECTED
                return report

            # 5. Stage 4: Bug Fix Reproducer Verification
            regress_res = self.regression_verifier.verify_bug_fix(
                baseline_dir=target_base_dir,
                patched_workspace_dir=workspace.workspace_path,
                exception_type=exception_type,
                target_file=patch.target_file,
            )
            report.bug_fix_verification = regress_res.status
            report.regression_tests = regress_res.status
            report.add_stage_result(regress_res)
            if regress_res.status != StageStatus.PASS:
                report.result = ValidationVerdict.PATCH_REJECTED
                return report

            # 6. Stage 5 & 6: Docker Sandbox Image & Container Health (if enabled)
            if self.enable_docker_sandbox:
                build_res = self.sandbox_manager.build_sandbox_image(
                    workspace_path=workspace.workspace_path,
                    incident_id=incident_id,
                    commit_sha=applied_sha,
                )
                report.docker_build = build_res.status
                report.add_stage_result(build_res)
                if build_res.status != StageStatus.PASS:
                    report.result = ValidationVerdict.PATCH_REJECTED
                    return report

                image_tag = build_res.details.get("image_tag", f"dimitri-repair-{incident_id.lower()}:{applied_sha[:8]}")
                health_res = self.sandbox_manager.run_sandbox_healthcheck(
                    image_tag=image_tag,
                    incident_id=incident_id,
                )
                report.sandbox_health = health_res.status
                report.add_stage_result(health_res)
                if health_res.status != StageStatus.PASS:
                    report.result = ValidationVerdict.PATCH_REJECTED
                    return report
            else:
                report.docker_build = StageStatus.SKIPPED
                report.sandbox_health = StageStatus.SKIPPED

            # All stages passed!
            report.result = ValidationVerdict.PATCH_ACCEPTED
            logger.info("Patch %s ACCEPTED for incident %s in %.2fs", patch.patch_id, incident_id, time.time() - start_time)
            return report

        except Exception as exc:
            logger.error("Unexpected error during patch validation pipeline: %s", exc)
            report.result = ValidationVerdict.PATCH_REJECTED
            report.failure_reasons.append(f"Pipeline Exception: {exc}")
            return report

        finally:
            if workspace:
                self.git_manager.cleanup_workspace(workspace)
                report.cleanup_performed = True
