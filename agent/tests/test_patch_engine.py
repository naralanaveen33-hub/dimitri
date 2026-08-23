"""
Unit tests for PatchEngine & End-to-End Patch Generation Lifecycle (Phase 6).
"""

import os
import sys
import unittest

AGENT_DIR = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
if AGENT_DIR not in sys.path:
    sys.path.insert(0, AGENT_DIR)

from patching.ai_provider import MockAIProvider
from patching.patch_engine import PatchEngine
from patching.patch_validator import PatchValidator


class TestPatchEngine(unittest.TestCase):
    def setUp(self):
        self.mock_provider = MockAIProvider(mode="valid_patch")
        self.validator = PatchValidator()
        self.engine = PatchEngine(
            ai_provider=self.mock_provider,
            validator=self.validator,
        )

    def test_successful_patch_generation_and_validation(self):
        result = self.engine.generate_and_validate_patch(
            incident_id="INC-2026-000101",
            target_file="app/main.py",
            exception_type="KeyError",
            error_message="'target_account_id'",
            root_cause="Missing key in mapping",
            source_context_snippet="_ = user_account_balances['target_account_id']",
        )
        self.assertTrue(result.is_success)
        self.assertIsNotNone(result.patch)
        self.assertTrue(result.validation_report.is_valid)
        self.assertTrue(result.branch_name.startswith("fix/incident-INC-2026-000101"))
        self.assertIsNotNone(result.commit_sha)

    def test_rejected_patch_generation(self):
        self.mock_provider.set_mode("secret_injection")
        result = self.engine.generate_and_validate_patch(
            incident_id="INC-2026-000102",
            target_file="app/main.py",
            exception_type="KeyError",
            error_message="'target_account_id'",
            root_cause="Missing key in mapping",
        )
        self.assertFalse(result.is_success)
        self.assertFalse(result.validation_report.is_valid)
        self.assertIn("Secret Detected", result.message)


if __name__ == "__main__":
    unittest.main()
