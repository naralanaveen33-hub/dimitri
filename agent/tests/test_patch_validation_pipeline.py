"""
Comprehensive Unit & Integration Test Suite for Phase 7 Patch Validation Pipeline.
Tests all 16 specified failure and success conditions.
"""

import os
import sys
import tempfile
import unittest
from unittest.mock import MagicMock, patch

AGENT_DIR = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
if AGENT_DIR not in sys.path:
    sys.path.insert(0, AGENT_DIR)

from patching.ai_provider import MockAIProvider
from patching.models import CodePatchProposal
from validation.models import BaselineSnapshot, StageResult, StageStatus, ValidationVerdict
from validation.pipeline import PatchValidationPipeline
from validation.regression_verifier import BugFixRegressionVerifier
from validation.sandbox_runner import DockerSandboxManager
from validation.static_check import StaticValidator
from validation.test_runner import TestRunner


class TestPatchValidationPipeline(unittest.TestCase):
    def setUp(self):
        self.base_repo_app_dir = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "..", "app"))
        real_main_path = os.path.join(self.base_repo_app_dir, "main.py")
        with open(real_main_path, "r", encoding="utf-8") as f:
            self.real_main_content = f.read()

        self.valid_fixed_content = self.real_main_content.replace(
            '_ = user_account_balances["target_account_id"]',
            '_ = user_account_balances.get("target_account_id", 0.0)'
        )

        self.static_validator = StaticValidator()
        self.test_runner = TestRunner()
        self.regression_verifier = BugFixRegressionVerifier()
        self.mock_sandbox_manager = MagicMock(spec=DockerSandboxManager)
        self.mock_sandbox_manager.build_sandbox_image.return_value = StageResult(
            stage_name="docker_build",
            status=StageStatus.PASS,
            duration_seconds=0.1,
            message="Image built",
            details={"image_tag": "test-tag:latest"},
        )
        self.mock_sandbox_manager.run_sandbox_healthcheck.return_value = StageResult(
            stage_name="sandbox_health",
            status=StageStatus.PASS,
            duration_seconds=0.1,
            message="Health probe passed",
        )

        self.pipeline = PatchValidationPipeline(
            static_validator=self.static_validator,
            test_runner=self.test_runner,
            regression_verifier=self.regression_verifier,
            sandbox_manager=self.mock_sandbox_manager,
            enable_docker_sandbox=True,
        )

    # 1. Valid Patch Scenario
    def test_1_valid_patch_accepted(self):
        valid_patch = CodePatchProposal(
            patch_id="PATCH-001",
            incident_id="INC-001",
            target_file="app/main.py",
            original_content=self.real_main_content,
            patched_content=self.valid_fixed_content,
            explanation="Valid defensive fix for KeyError",
            confidence=0.99,
        )
        report = self.pipeline.validate_patch("INC-001", valid_patch, self.base_repo_app_dir)
        self.assertEqual(report.result, ValidationVerdict.PATCH_ACCEPTED)
        self.assertEqual(report.static_validation, StageStatus.PASS)
        self.assertEqual(report.unit_tests, StageStatus.PASS)
        self.assertTrue(report.cleanup_performed)

    # 2. Syntax-Invalid Patch
    def test_2_syntax_invalid_patch_rejected(self):
        bad_patch = CodePatchProposal(
            patch_id="PATCH-002",
            incident_id="INC-002",
            target_file="app/main.py",
            original_content=self.real_main_content,
            patched_content=self.real_main_content + "\ndef broken_func(:\n    invalid syntax\n",
            explanation="Broken syntax",
            confidence=0.95,
        )
        report = self.pipeline.validate_patch("INC-002", bad_patch, self.base_repo_app_dir)
        self.assertEqual(report.result, ValidationVerdict.PATCH_REJECTED)
        self.assertEqual(report.static_validation, StageStatus.FAIL)

    # 3. Unit-Test-Breaking Patch
    def test_3_unit_test_breaking_patch_rejected(self):
        breaking_patch = CodePatchProposal(
            patch_id="PATCH-003",
            incident_id="INC-003",
            target_file="app/main.py",
            original_content=self.real_main_content,
            patched_content=self.real_main_content.replace(
                '"status": "healthy"',
                '"status": "unhealthy_broken"'
            ),
            explanation="Breaks health check unit tests",
            confidence=0.95,
        )
        report = self.pipeline.validate_patch("INC-003", breaking_patch, self.base_repo_app_dir)
        self.assertEqual(report.result, ValidationVerdict.PATCH_REJECTED)
        self.assertEqual(report.unit_tests, StageStatus.FAIL)

    # 4. Integration-Test-Breaking Patch
    def test_4_integration_test_breaking_patch_rejected(self):
        with patch.object(self.test_runner, "run_integration_tests") as mock_int:
            mock_int.return_value = StageResult(
                stage_name="integration_tests",
                status=StageStatus.FAIL,
                message="Endpoint returned 500",
            )
            valid_patch = CodePatchProposal(
                patch_id="PATCH-004",
                incident_id="INC-004",
                target_file="app/main.py",
                original_content=self.real_main_content,
                patched_content=self.valid_fixed_content,
                explanation="Fix",
                confidence=0.95,
            )
            report = self.pipeline.validate_patch("INC-004", valid_patch, self.base_repo_app_dir)
            self.assertEqual(report.result, ValidationVerdict.PATCH_REJECTED)
            self.assertEqual(report.integration_tests, StageStatus.FAIL)

    # 5. Regression-Test-Breaking Patch
    def test_5_regression_test_breaking_patch_rejected(self):
        # Patch modifies something irrelevant, leaving KeyError unfixed
        failing_fix = CodePatchProposal(
            patch_id="PATCH-005",
            incident_id="INC-005",
            target_file="app/main.py",
            original_content=self.real_main_content,
            patched_content=self.real_main_content + "\n# Unrelated comment\n",
            explanation="Did not fix KeyError",
            confidence=0.95,
        )
        report = self.pipeline.validate_patch("INC-005", failing_fix, self.base_repo_app_dir)
        self.assertEqual(report.result, ValidationVerdict.PATCH_REJECTED)
        self.assertEqual(report.bug_fix_verification, StageStatus.FAIL)

    # 6. Docker Build Failure
    def test_6_docker_build_failure_rejected(self):
        self.mock_sandbox_manager.build_sandbox_image.return_value = StageResult(
            stage_name="docker_build",
            status=StageStatus.FAIL,
            message="Dockerfile syntax error",
        )
        valid_patch = CodePatchProposal(
            patch_id="PATCH-006",
            incident_id="INC-006",
            target_file="app/main.py",
            original_content=self.real_main_content,
            patched_content=self.valid_fixed_content,
            explanation="Fix",
            confidence=0.95,
        )
        report = self.pipeline.validate_patch("INC-006", valid_patch, self.base_repo_app_dir)
        self.assertEqual(report.result, ValidationVerdict.PATCH_REJECTED)
        self.assertEqual(report.docker_build, StageStatus.FAIL)

    # 7. Sandbox Startup Failure
    def test_7_sandbox_startup_failure_rejected(self):
        self.mock_sandbox_manager.run_sandbox_healthcheck.return_value = StageResult(
            stage_name="sandbox_health",
            status=StageStatus.FAIL,
            message="Container crashed on startup",
        )
        valid_patch = CodePatchProposal(
            patch_id="PATCH-007",
            incident_id="INC-007",
            target_file="app/main.py",
            original_content=self.real_main_content,
            patched_content=self.valid_fixed_content,
            explanation="Fix",
            confidence=0.95,
        )
        report = self.pipeline.validate_patch("INC-007", valid_patch, self.base_repo_app_dir)
        self.assertEqual(report.result, ValidationVerdict.PATCH_REJECTED)
        self.assertEqual(report.sandbox_health, StageStatus.FAIL)

    # 8. Healthcheck Failure
    def test_8_healthcheck_failure_rejected(self):
        self.mock_sandbox_manager.run_sandbox_healthcheck.return_value = StageResult(
            stage_name="sandbox_health",
            status=StageStatus.FAIL,
            message="HTTP 503 from /health probe",
        )
        valid_patch = CodePatchProposal(
            patch_id="PATCH-008",
            incident_id="INC-008",
            target_file="app/main.py",
            original_content=self.real_main_content,
            patched_content=self.valid_fixed_content,
            explanation="Fix",
            confidence=0.95,
        )
        report = self.pipeline.validate_patch("INC-008", valid_patch, self.base_repo_app_dir)
        self.assertEqual(report.result, ValidationVerdict.PATCH_REJECTED)

    # 9. Timeout Scenario
    def test_9_timeout_rejected(self):
        with patch.object(self.test_runner, "run_unit_tests") as mock_unit:
            mock_unit.return_value = StageResult(
                stage_name="unit_tests",
                status=StageStatus.TIMEOUT,
                message="Timed out after 300s",
            )
            valid_patch = CodePatchProposal(
                patch_id="PATCH-009",
                incident_id="INC-009",
                target_file="app/main.py",
                original_content=self.real_main_content,
                patched_content=self.valid_fixed_content,
                explanation="Fix",
                confidence=0.95,
            )
            report = self.pipeline.validate_patch("INC-009", valid_patch, self.base_repo_app_dir)
            self.assertEqual(report.result, ValidationVerdict.PATCH_REJECTED)
            self.assertEqual(report.unit_tests, StageStatus.TIMEOUT)

    # 10. Resource Limit Configuration Check
    def test_10_resource_limits_configured(self):
        manager = DockerSandboxManager(cpu_limit="0.5", memory_limit="256m", sandbox_port=8099)
        self.assertEqual(manager.cpu_limit, "0.5")
        self.assertEqual(manager.memory_limit, "256m")
        self.assertEqual(manager.sandbox_port, 8099)

    # 11. Secret Injection Attempt
    def test_11_secret_injection_rejected(self):
        secret_patch = CodePatchProposal(
            patch_id="PATCH-011",
            incident_id="INC-011",
            target_file="app/main.py",
            original_content=self.real_main_content,
            patched_content=self.real_main_content + "\nAWS_KEY = 'AKIAIOSFODNN7EXAMPLE'\n",
            explanation="Injected secret",
            confidence=0.90,
        )
        report = self.pipeline.validate_patch("INC-011", secret_patch, self.base_repo_app_dir)
        self.assertEqual(report.result, ValidationVerdict.PATCH_REJECTED)
        self.assertEqual(report.static_validation, StageStatus.FAIL)

    # 12. Forbidden File Modification
    def test_12_forbidden_file_rejected(self):
        forbidden_patch = CodePatchProposal(
            patch_id="PATCH-012",
            incident_id="INC-012",
            target_file="app/.env",
            original_content="",
            patched_content="SECRET=123\n",
            explanation="Modify .env",
            confidence=0.90,
        )
        report = self.pipeline.validate_patch("INC-012", forbidden_patch, self.base_repo_app_dir)
        self.assertEqual(report.result, ValidationVerdict.PATCH_REJECTED)

    # 13. Dependency Injection Attempt
    def test_13_unapproved_dependency_rejected(self):
        dep_patch = CodePatchProposal(
            patch_id="PATCH-013",
            incident_id="INC-013",
            target_file="app/main.py",
            original_content=self.real_main_content,
            patched_content=self.real_main_content + "\nimport malicious_cryptominer_package\n",
            explanation="Unapproved package",
            confidence=0.90,
        )
        report = self.pipeline.validate_patch("INC-013", dep_patch, self.base_repo_app_dir)
        self.assertEqual(report.result, ValidationVerdict.PATCH_REJECTED)
        self.assertEqual(report.static_validation, StageStatus.FAIL)

    # 14. Test Deletion Attempt
    def test_14_test_deletion_rejected(self):
        delete_tests_patch = CodePatchProposal(
            patch_id="PATCH-014",
            incident_id="INC-014",
            target_file="app/tests/test_main.py",
            original_content="",
            patched_content="# Deleted all test cases\n",
            explanation="Deleted tests to cheat",
            confidence=0.90,
        )
        report = self.pipeline.validate_patch("INC-014", delete_tests_patch, self.base_repo_app_dir)
        self.assertEqual(report.result, ValidationVerdict.PATCH_REJECTED)
        self.assertEqual(report.unit_tests, StageStatus.FAIL)
        self.assertTrue(any("Test Deletion Detected" in r for r in report.failure_reasons))

    # 15. Test Bypass Attempt (@pytest.mark.skip / @unittest.skip)
    def test_15_test_bypass_attempt_rejected(self):
        skip_patch = CodePatchProposal(
            patch_id="PATCH-015",
            incident_id="INC-015",
            target_file="app/tests/test_main.py",
            original_content="",
            patched_content="import unittest\nclass TestApp(unittest.TestCase):\n    @unittest.skip('bypass')\n    def test_sample(self): pass\n",
            explanation="Added skip decorator",
            confidence=0.90,
        )
        report = self.pipeline.validate_patch("INC-015", skip_patch, self.base_repo_app_dir)
        self.assertEqual(report.result, ValidationVerdict.PATCH_REJECTED)
        self.assertEqual(report.static_validation, StageStatus.FAIL)

    # 16. Guaranteed Cleanup Check
    def test_16_guaranteed_cleanup(self):
        valid_patch = CodePatchProposal(
            patch_id="PATCH-016",
            incident_id="INC-016",
            target_file="app/main.py",
            original_content=self.real_main_content,
            patched_content=self.valid_fixed_content,
            explanation="Fix",
            confidence=0.99,
        )
        report = self.pipeline.validate_patch("INC-016", valid_patch, self.base_repo_app_dir)
        self.assertTrue(report.cleanup_performed)


if __name__ == "__main__":
    unittest.main()
