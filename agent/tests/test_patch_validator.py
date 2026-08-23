"""
Unit tests for PatchValidator (Phase 6).
"""

import os
import sys
import unittest

AGENT_DIR = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
if AGENT_DIR not in sys.path:
    sys.path.insert(0, AGENT_DIR)

from patching.ai_provider import MockAIProvider
from patching.models import CodePatchProposal
from patching.patch_validator import PatchValidator


class TestPatchValidator(unittest.TestCase):
    def setUp(self):
        self.validator = PatchValidator()
        self.provider = MockAIProvider()
        self.sample_code = """
def run_computation():
    data = {"k": 100}
    return data["k"]
"""

    def test_valid_patch_passes_all_checks(self):
        self.provider.set_mode("valid_patch")
        proposal = self.provider.generate_patch(
            incident_id="INC-2026-000001",
            target_file="app/main.py",
            original_content=self.sample_code,
            exception_type="KeyError",
            error_message="",
            root_cause="",
            source_context_snippet="",
        )
        report = self.validator.validate(proposal)
        self.assertTrue(report.is_valid)
        self.assertEqual(len(report.errors), 0)
        self.assertTrue(report.ast_valid)
        self.assertEqual(len(report.secrets_detected), 0)

    def test_reject_forbidden_target_file(self):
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
        report = self.validator.validate(proposal)
        self.assertFalse(report.is_valid)
        self.assertTrue(any("Forbidden Target File" in e for e in report.errors))

    def test_reject_path_traversal(self):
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
        report = self.validator.validate(proposal)
        self.assertFalse(report.is_valid)
        self.assertTrue(any("Path Traversal Rejected" in e for e in report.errors))

    def test_reject_malformed_syntax(self):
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
        report = self.validator.validate(proposal)
        self.assertFalse(report.is_valid)
        self.assertFalse(report.ast_valid)
        self.assertTrue(any("Syntax Error" in e for e in report.errors))

    def test_reject_secret_injection(self):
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
        report = self.validator.validate(proposal)
        self.assertFalse(report.is_valid)
        self.assertGreater(len(report.secrets_detected), 0)

    def test_reject_dangerous_tokens(self):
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
        report = self.validator.validate(proposal)
        self.assertFalse(report.is_valid)
        self.assertIn("os.system(", report.forbidden_tokens_detected)

    def test_reject_low_confidence_patch(self):
        self.provider.set_mode("low_confidence_response")
        proposal = self.provider.generate_patch(
            incident_id="INC-2026-000007",
            target_file="app/main.py",
            original_content=self.sample_code,
            exception_type="KeyError",
            error_message="",
            root_cause="",
            source_context_snippet="",
        )
        report = self.validator.validate(proposal)
        self.assertFalse(report.is_valid)
        self.assertTrue(any("Low Confidence" in e for e in report.errors))


if __name__ == "__main__":
    unittest.main()
