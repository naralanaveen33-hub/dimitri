"""
Unit tests for ErrorClassifier (Phase 5).
"""

import os
import sys
import unittest

AGENT_DIR = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
if AGENT_DIR not in sys.path:
    sys.path.insert(0, AGENT_DIR)

from diagnostics.error_classifier import ErrorClassifier


class TestErrorClassifier(unittest.TestCase):
    def setUp(self):
        self.classifier = ErrorClassifier()

    def test_classify_standard_exceptions(self):
        # 1. KeyError
        res = self.classifier.classify("KeyError", "'session_token'")
        self.assertEqual(res.category, "MAPPING_LOOKUP_FAILURE")
        self.assertGreaterEqual(res.default_confidence, 0.90)
        self.assertEqual(res.risk_level, "LOW")
        self.assertIn("session_token", res.likely_cause_template)

        # 2. TypeError
        res = self.classifier.classify("TypeError", "unsupported operand type(s)")
        self.assertEqual(res.category, "TYPE_INCOMPATIBILITY")
        self.assertGreaterEqual(res.default_confidence, 0.90)

        # 3. ValueError
        res = self.classifier.classify("ValueError", "invalid literal for int()")
        self.assertEqual(res.category, "INVALID_ARGUMENT_VALUE")
        self.assertGreaterEqual(res.default_confidence, 0.90)

        # 4. ZeroDivisionError
        res = self.classifier.classify("ZeroDivisionError", "division by zero")
        self.assertEqual(res.category, "ARITHMETIC_DIVISION_BY_ZERO")
        self.assertGreaterEqual(res.default_confidence, 0.95)

        # 5. IndexError
        res = self.classifier.classify("IndexError", "list index out of range")
        self.assertEqual(res.category, "SEQUENCE_INDEX_OUT_OF_BOUNDS")
        self.assertGreaterEqual(res.default_confidence, 0.90)

        # 6. AttributeError
        res = self.classifier.classify("AttributeError", "'NoneType' object has no attribute 'val'")
        self.assertEqual(res.category, "ATTRIBUTE_RESOLUTION_FAILURE")
        self.assertGreaterEqual(res.default_confidence, 0.90)

    def test_classify_unknown_error_yields_uncertain(self):
        res = self.classifier.classify("CustomDomainUnmappedException", "Unexpected internal state")
        self.assertEqual(res.category, "DIAGNOSIS_UNCERTAIN")
        self.assertLess(res.default_confidence, 0.70)
        self.assertEqual(res.risk_level, "HIGH")


if __name__ == "__main__":
    unittest.main()
