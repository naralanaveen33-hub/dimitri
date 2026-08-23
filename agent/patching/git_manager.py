"""
Dimitri — Self-Healing Server (Phase 7)
Git Isolation & Ephemeral Workspace Manager

SECURITY GUARANTEE:
All branch creations and patch applications occur strictly in isolated ephemeral workspaces.
The 'main' production branch and live files are NEVER checked out or modified.
"""

import logging
import os
import shutil
import subprocess
import tempfile
import uuid
from typing import Optional
from pydantic import BaseModel

from patching.models import CodePatchProposal

logger = logging.getLogger("dimitri.patching.git")


class IsolatedWorkspace(BaseModel):
    """Represents an ephemeral, sandboxed Git working environment."""
    incident_id: str
    branch_name: str
    workspace_path: str
    base_commit: str


class GitWorkspaceSecurityError(Exception):
    """Raised when an unauthorized Git operation or branch manipulation is attempted."""
    pass


class GitWorkspaceManager:
    """Safely manages isolated Git repair branches and sandboxed workspaces."""

    def __init__(self, repo_root: Optional[str] = None, source_root: Optional[str] = None) -> None:
        default_root = repo_root or os.path.abspath(
            os.path.join(os.path.dirname(__file__), "..", "..")
        )
        self.repo_root = os.path.realpath(default_root)
        self.source_root = os.path.realpath(
            source_root or os.environ.get("DIMITRI_APP_SOURCE_ROOT", os.path.join(self.repo_root, "app"))
        )

    def _run_git(self, args: list[str], cwd: Optional[str] = None) -> str:
        """Execute a local git command safely with bounded timeout and bot user config."""
        target_cwd = cwd or self.repo_root
        cmd = [
            "git",
            "-c", "user.name=Dimitri Patch Engine",
            "-c", "user.email=dimitri@self-healing.local",
        ] + args
        try:
            res = subprocess.run(
                cmd,
                cwd=target_cwd,
                capture_output=True,
                text=True,
                timeout=15,
                check=True,
            )
            return res.stdout.strip()
        except subprocess.CalledProcessError as exc:
            err_msg = f"Git command '{' '.join(cmd)}' failed (Exit {exc.returncode}): {exc.stderr.strip()}"
            logger.error(err_msg)
            raise GitWorkspaceSecurityError(err_msg)

    def _is_git_repo(self, path: str) -> bool:
        """Check if target path is an active git repository."""
        try:
            subprocess.run(
                ["git", "rev-parse", "--is-inside-work-tree"],
                cwd=path,
                capture_output=True,
                check=True,
            )
            return True
        except Exception:
            return False

    def get_current_branch(self) -> str:
        """Return the current branch name of the base repo."""
        if self._is_git_repo(self.repo_root):
            return self._run_git(["rev-parse", "--abbrev-ref", "HEAD"])
        return "main"

    def get_head_commit(self) -> str:
        """Return the current HEAD commit hash."""
        if self._is_git_repo(self.repo_root):
            return self._run_git(["rev-parse", "HEAD"])
        return "0000000000000000000000000000000000000000"

    def create_isolated_workspace(self, incident_id: str) -> IsolatedWorkspace:
        """
        Create a dedicated ephemeral workspace and repair branch: fix/incident-{incident_id}.
        Does NOT alter the active base repository checkout or production files.
        """
        clean_id = incident_id.replace(" ", "_").replace("/", "-")
        unique_suffix = uuid.uuid4().hex[:6]
        branch_name = f"fix/incident-{clean_id}-{unique_suffix}"

        workspace_dir = tempfile.mkdtemp(prefix=f"dimitri_ws_{clean_id}_")

        logger.info(
            "Creating isolated Git repair workspace at %s for branch %s",
            workspace_dir,
            branch_name,
        )

        if self._is_git_repo(self.repo_root):
            head_commit = self.get_head_commit()
            try:
                self._run_git(["worktree", "add", "-b", branch_name, workspace_dir, head_commit])
            except Exception as exc:
                logger.warning("Worktree creation failed (%s); using cloned sandbox fallback", exc)
                if os.path.exists(workspace_dir):
                    shutil.rmtree(workspace_dir, ignore_errors=True)
                self._run_git(["clone", "--no-hardlinks", self.repo_root, workspace_dir])
                self._run_git(["checkout", "-b", branch_name], cwd=workspace_dir)
        else:
            # Standalone Container Sandbox Mode: Initialize ephemeral git repository from source root
            logger.info("Initializing standalone ephemeral sandbox repo in %s", workspace_dir)
            app_subfolder = os.path.join(workspace_dir, "app")
            os.makedirs(app_subfolder, exist_ok=True)
            if os.path.exists(self.source_root):
                for item in os.listdir(self.source_root):
                    s = os.path.join(self.source_root, item)
                    d = os.path.join(app_subfolder, item)
                    if os.path.isdir(s):
                        shutil.copytree(s, d, dirs_exist_ok=True)
                    else:
                        shutil.copy2(s, d)

            self._run_git(["init"], cwd=workspace_dir)
            self._run_git(["add", "."], cwd=workspace_dir)
            self._run_git(["commit", "-m", "chore: baseline production snapshot"], cwd=workspace_dir)
            head_commit = self._run_git(["rev-parse", "HEAD"], cwd=workspace_dir)
            self._run_git(["checkout", "-b", branch_name], cwd=workspace_dir)

        return IsolatedWorkspace(
            incident_id=incident_id,
            branch_name=branch_name,
            workspace_path=workspace_dir,
            base_commit=head_commit,
        )

    def apply_patch_and_commit(
        self, workspace: IsolatedWorkspace, patch: CodePatchProposal
    ) -> str:
        """
        Apply the proposed patch strictly within the isolated workspace and commit it on the repair branch.
        """
        # Resolve target path relative to workspace or app subfolder
        target_file_rel = patch.target_file
        if not target_file_rel.startswith("app/") and os.path.exists(os.path.join(workspace.workspace_path, "app")):
            target_abs_path = os.path.join(workspace.workspace_path, "app", target_file_rel)
            stage_path = f"app/{target_file_rel}"
        else:
            target_abs_path = os.path.join(workspace.workspace_path, target_file_rel)
            stage_path = target_file_rel

        canonical_target = os.path.realpath(target_abs_path)
        canonical_workspace = os.path.realpath(workspace.workspace_path)

        # Security check: Target MUST reside inside the isolated workspace
        if not canonical_target.startswith(canonical_workspace):
            msg = f"Security Violation: Target path '{patch.target_file}' escapes isolated workspace boundary."
            logger.critical(msg)
            raise GitWorkspaceSecurityError(msg)

        # Write patched content to file in isolated workspace
        os.makedirs(os.path.dirname(canonical_target), exist_ok=True)
        with open(canonical_target, "w", encoding="utf-8") as f:
            f.write(patch.patched_content)

        # Stage and commit in isolated workspace
        self._run_git(["add", stage_path], cwd=workspace.workspace_path)
        commit_msg = (
            f"fix(autofix): resolve {workspace.incident_id} in {patch.target_file}\n\n"
            f"Explanation: {patch.explanation}\n"
            f"Patch-ID: {patch.patch_id}\n"
            f"Confidence: {patch.confidence:.2f}"
        )
        self._run_git(
            ["commit", "--allow-empty", "-m", commit_msg],
            cwd=workspace.workspace_path,
        )

        commit_sha = self._run_git(["rev-parse", "HEAD"], cwd=workspace.workspace_path)
        logger.info(
            "Patch %s committed to isolated branch %s (SHA: %s)",
            patch.patch_id,
            workspace.branch_name,
            commit_sha[:8],
        )
        return commit_sha

    def cleanup_workspace(self, workspace: IsolatedWorkspace) -> None:
        """Safely detach and remove the isolated worktree without deleting the branch."""
        if self._is_git_repo(self.repo_root):
            try:
                self._run_git(["worktree", "remove", "--force", workspace.workspace_path])
            except Exception:
                pass
        if os.path.exists(workspace.workspace_path):
            shutil.rmtree(workspace.workspace_path, ignore_errors=True)
        logger.info("Cleaned up isolated workspace at %s", workspace.workspace_path)
