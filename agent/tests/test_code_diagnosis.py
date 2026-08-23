"""
Unit tests for CodeDiagnosisEngine and RepairPlanner (Phase 5).
"""

import os
import sys
import tempfile
import unittest

AGENT_DIR = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
if AGENT_DIR not in sys.path:
    sys.path.insert(0, AGENT_DIR)

from diagnostics.diagnosis import CodeDiagnosisEngine
from diagnostics.evidence import ErrorEvidence


class TestCodeDiagnosisEngine(unittest.TestCase):
    def setUp(self):
        self.temp_dir = tempfile.TemporaryDirectory()
        self.source_root = self.temp_dir.name

        # Create dummy main.py in temporary source root
        self.main_file = os.path.join(self.source_root, "main.py")
        with open(self.main_file, "w") as f:
            f.write(
                """def get_user_balance(user_id):\n"""
                """    balances = {"u1": 100}\n"""
                """    return balances[user_id]\n"""
            )

        self.engine = CodeDiagnosisEngine(source_root=self.source_root)

    def tearDown(self):
        self.temp_dir.cleanup()

    def test_key_error_complete_diagnosis(self):
        sample_tb = f"""
Traceback (most recent call last):
  File "{self.main_file}", line 3, in get_user_balance
    return balances[user_id]
KeyError: 'u999'
"""
        evidence = ErrorEvidence(
            incident_id="INC-2026-000001",
            service="test-app",
            exception_type="KeyError",
            exception_message="'u999'",
            raw_traceback=sample_tb,
            app_version="0.1.0",
        )

        diagnosis = self.engine.diagnose(evidence)
        self.assertEqual(diagnosis.error_type, "KeyError")
        self.assertEqual(diagnosis.affected_file, "main.py")
        self.assertEqual(diagnosis.affected_line, 3)
        self.assertEqual(diagnosis.affected_function, "get_user_balance")
        self.assertGreaterEqual(diagnosis.confidence, 0.90)
        self.assertEqual(diagnosis.confidence_category, "HIGH")
        self.assertEqual(diagnosis.risk_level, "LOW")
        self.assertIsNotNone(diagnosis.source_context)
        self.assertIn("return balances[user_id]", diagnosis.source_context.formatted_snippet)

        # Check repair plan
        plan = diagnosis.repair_plan
        self.assertTrue(plan.requires_code_change)
        self.assertFalse(plan.requires_dependency_change)
        self.assertGreater(len(plan.steps), 2)
        self.assertIn("NO AUTOMATIC APPLICATION", plan.safety_disclaimer)

    def test_unknown_error_yields_uncertain_and_low_confidence(self):
        evidence = ErrorEvidence(
            incident_id="INC-2026-000002",
            service="test-app",
            exception_type="UnrecognizedInternalException",
            exception_message="Weird glitch",
            raw_traceback="",
        )
        diagnosis = self.engine.diagnose(evidence)
        self.assertIn("DIAGNOSIS_UNCERTAIN", diagnosis.root_cause)
        self.assertLess(diagnosis.confidence, 0.70)
        self.assertEqual(diagnosis.confidence_category, "LOW")
        self.assertEqual(diagnosis.risk_level, "HIGH")


if __name__ == "__main__":
    unittest.main()
