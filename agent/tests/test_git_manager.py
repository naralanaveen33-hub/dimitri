"""
Unit tests for GitWorkspaceManager (Phase 6).
"""

import os
import sys
import unittest

AGENT_DIR = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
if AGENT_DIR not in sys.path:
    sys.path.insert(0, AGENT_DIR)

from patching.git_manager import GitWorkspaceManager
from patching.models import CodePatchProposal


class TestGitWorkspaceManager(unittest.TestCase):
    def setUp(self):
        self.git_manager = GitWorkspaceManager()
        self.incident_id = "INC-TEST-999999"

    def test_isolated_workspace_lifecycle(self):
        # 1. Check current branch is base branch
        base_branch = self.git_manager.get_current_branch()

        # 2. Create isolated workspace
        workspace = self.git_manager.create_isolated_workspace(self.incident_id)
        self.assertTrue(os.path.exists(workspace.workspace_path))
        self.assertTrue(workspace.branch_name.startswith(f"fix/incident-{self.incident_id}"))

        # 3. Apply patch inside isolated workspace
        patch = CodePatchProposal(
            patch_id="PATCH-TEST-001",
            incident_id=self.incident_id,
            target_file="app/main.py",
            original_content="# original",
            patched_content="# patched in test\ndef patched_func(): pass\n",
            explanation="Test patch",
            confidence=0.99,
        )
        commit_sha = self.git_manager.apply_patch_and_commit(workspace, patch)
        self.assertTrue(bool(commit_sha))

        # 4. Clean up workspace worktree
        self.git_manager.cleanup_workspace(workspace)
        self.assertFalse(os.path.exists(workspace.workspace_path))

        # 5. Verify base repo is STILL on the base branch (e.g. main)
        after_branch = self.git_manager.get_current_branch()
        self.assertEqual(base_branch, after_branch)


if __name__ == "__main__":
    unittest.main()
