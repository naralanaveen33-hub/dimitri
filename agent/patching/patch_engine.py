"""
Dimitri — Self-Healing Server (Phase 6)
Patch Generation & Isolated Workspace Orchestrator
"""

import logging
import os
from typing import Optional
from pydantic import BaseModel

from patching.ai_provider import AIProviderProtocol, MockAIProvider
from patching.git_manager import GitWorkspaceManager
from patching.models import CodePatchProposal, PatchValidationReport
from patching.patch_validator import PatchValidator

logger = logging.getLogger("dimitri.patching.engine")


class PatchGenerationResult(BaseModel):
    """Result of the complete patch generation and isolated validation lifecycle."""
    is_success: bool
    incident_id: str
    patch: Optional[CodePatchProposal] = None
    validation_report: PatchValidationReport
    branch_name: Optional[str] = None
    commit_sha: Optional[str] = None
    message: str = ""


class PatchEngine:
    """Orchestrates AI patch formulation, validation, and isolated Git commits."""

    def __init__(
        self,
        ai_provider: Optional[AIProviderProtocol] = None,
        validator: Optional[PatchValidator] = None,
        git_manager: Optional[GitWorkspaceManager] = None,
        app_source_root: Optional[str] = None,
    ) -> None:
        self.ai_provider = ai_provider or MockAIProvider()
        self.validator = validator or PatchValidator()
        self.git_manager = git_manager or GitWorkspaceManager()
        default_app_root = app_source_root or os.path.abspath(
            os.path.join(os.path.dirname(__file__), "..", "..", "app")
        )
        self.app_source_root = os.path.realpath(default_app_root)

    def generate_and_validate_patch(
        self,
        incident_id: str,
        target_file: str,
        exception_type: str,
        error_message: str,
        root_cause: str,
        source_context_snippet: str = "",
    ) -> PatchGenerationResult:
        """
        Execute safe patch generation pipeline:
        1. Read original content from base application source.
        2. Formulate patch with AI provider.
        3. Validate patch against 6 security & syntax checks.
        4. If valid, apply and commit to isolated Git repair branch.
        """
        logger.info(
            "Initiating patch generation for incident %s on %s (%s)",
            incident_id,
            target_file,
            exception_type,
        )

        # 1. Read original content
        normalized_target = target_file.replace("app/", "")
        candidate_paths = [
            os.path.join(self.app_source_root, normalized_target),
            os.path.join(self.app_source_root, target_file),
            target_file,
        ]
        resolved_orig_path = None
        for p in candidate_paths:
            if os.path.exists(p) and os.path.isfile(p):
                resolved_orig_path = p
                break

        if not resolved_orig_path:
            orig_content = "# Target file content unavailable"
        else:
            with open(resolved_orig_path, "r", encoding="utf-8", errors="replace") as f:
                orig_content = f.read()

        # Relative path within repo (e.g. app/main.py)
        rel_target_file = f"app/{normalized_target}" if not target_file.startswith("app/") else target_file

        # 2. Call AI Provider
        patch_proposal = self.ai_provider.generate_patch(
            incident_id=incident_id,
            target_file=rel_target_file,
            original_content=orig_content,
            exception_type=exception_type,
            error_message=error_message,
            root_cause=root_cause,
            source_context_snippet=source_context_snippet,
        )
        patch_proposal.generate_diff()

        # 3. Validate Patch
        validation_report = self.validator.validate(patch_proposal)

        if not validation_report.is_valid:
            err_summary = "; ".join(validation_report.errors)
            logger.warning(
                "Patch %s REJECTED for incident %s: %s",
                patch_proposal.patch_id,
                incident_id,
                err_summary,
            )
            return PatchGenerationResult(
                is_success=False,
                incident_id=incident_id,
                patch=patch_proposal,
                validation_report=validation_report,
                message=f"Patch validation failed: {err_summary}",
            )

        # 4. Isolated Git Workspace Application & Commit
        workspace = None
        commit_sha = None
        branch_name = None
        try:
            workspace = self.git_manager.create_isolated_workspace(incident_id)
            branch_name = workspace.branch_name
            commit_sha = self.git_manager.apply_patch_and_commit(workspace, patch_proposal)
            logger.info(
                "Patch %s successfully committed to isolated branch %s (Commit: %s)",
                patch_proposal.patch_id,
                branch_name,
                commit_sha[:8],
            )
        except Exception as exc:
            logger.error("Failed to commit patch in isolated workspace: %s", exc)
            return PatchGenerationResult(
                is_success=False,
                incident_id=incident_id,
                patch=patch_proposal,
                validation_report=validation_report,
                branch_name=branch_name,
                message=f"Git isolation workspace error: {exc}",
            )
        finally:
            if workspace:
                self.git_manager.cleanup_workspace(workspace)

        return PatchGenerationResult(
            is_success=True,
            incident_id=incident_id,
            patch=patch_proposal,
            validation_report=validation_report,
            branch_name=branch_name,
            commit_sha=commit_sha,
            message="Patch successfully generated, validated, and committed to isolated repair branch.",
        )
