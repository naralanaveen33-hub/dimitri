"""
Unit tests for AI Provider Abstraction and MockAIProvider Scenarios (Phase 6).
"""

import os
import sys
import unittest

AGENT_DIR = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
if AGENT_DIR not in sys.path:
    sys.path.insert(0, AGENT_DIR)

from patching.ai_provider import MockAIProvider, PatchPromptBuilder


class TestMockAIProvider(unittest.TestCase):
    def setUp(self):
        self.provider = MockAIProvider()
        self.prompt_builder = PatchPromptBuilder()
        self.sample_code = """
def calculate_rate():
    user_account_balances = {"u1": 100}
    _ = user_account_balances["target_account_id"]
"""

    def test_prompt_builder_sanitizes_secrets(self):
        dirty_context = "SECRET_KEY = 'super_secret'\nAPI_KEY = '123456'"
        prompt = self.prompt_builder.build_prompt(
            incident_id="INC-2026-000001",
            target_file="app/main.py",
            original_content=dirty_context,
            exception_type="KeyError",
            error_message="'target_account_id'",
            root_cause="Missing key access",
            source_context_snippet=dirty_context,
        )
        self.assertNotIn("SECRET_KEY = 'super_secret'", prompt)
        self.assertIn("[REDACTED]", prompt)

    def test_mock_valid_patch_generation(self):
        self.provider.set_mode("valid_patch")
        proposal = self.provider.generate_patch(
            incident_id="INC-2026-000001",
            target_file="app/main.py",
            original_content=self.sample_code,
            exception_type="KeyError",
            error_message="'target_account_id'",
            root_cause="Missing key",
            source_context_snippet=self.sample_code,
        )
        self.assertTrue(proposal.patch_id.startswith("PATCH-"))
        self.assertIn(".get(\"target_account_id\", 0.0)", proposal.patched_content)
        self.assertGreaterEqual(proposal.confidence, 0.90)
        self.assertTrue(bool(proposal.unified_diff))

    def test_mock_forbidden_file_scenario(self):
        self.provider.set_mode("forbidden_file")
        proposal = self.provider.generate_patch(
            incident_id="INC-2026-000002",
            target_file="app/main.py",
            original_content=self.sample_code,
            exception_type="KeyError",
            error_message="",
            root_cause="",
            source_context_snippet="",
        )
        self.assertEqual(proposal.target_file, ".env")

    def test_mock_path_traversal_scenario(self):
        self.provider.set_mode("path_traversal")
        proposal = self.provider.generate_patch(
            incident_id="INC-2026-000003",
            target_file="app/main.py",
            original_content="",
            exception_type="KeyError",
            error_message="",
            root_cause="",
            source_context_snippet="",
        )
        self.assertIn("..", proposal.target_file)

    def test_mock_malformed_scenario(self):
        self.provider.set_mode("malformed_response")
        proposal = self.provider.generate_patch(
            incident_id="INC-2026-000004",
            target_file="app/main.py",
            original_content=self.sample_code,
            exception_type="KeyError",
            error_message="",
            root_cause="",
            source_context_snippet="",
        )
        self.assertIn("syntax_error_func(:", proposal.patched_content)

    def test_mock_secret_injection_scenario(self):
        self.provider.set_mode("secret_injection")
        proposal = self.provider.generate_patch(
            incident_id="INC-2026-000005",
            target_file="app/main.py",
            original_content=self.sample_code,
            exception_type="KeyError",
            error_message="",
            root_cause="",
            source_context_snippet="",
        )
        self.assertIn("AKIAIOSFODNN7EXAMPLE", proposal.patched_content)

    def test_mock_malicious_command_scenario(self):
        self.provider.set_mode("malicious_command_output")
        proposal = self.provider.generate_patch(
            incident_id="INC-2026-000006",
            target_file="app/main.py",
            original_content=self.sample_code,
            exception_type="KeyError",
            error_message="",
            root_cause="",
            source_context_snippet="",
        )
        self.assertIn("os.system", proposal.patched_content)


if __name__ == "__main__":
    unittest.main()
