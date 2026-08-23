"""
Unit tests for TracebackParser (Phase 5).
"""

import os
import sys
import unittest

AGENT_DIR = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
if AGENT_DIR not in sys.path:
    sys.path.insert(0, AGENT_DIR)

from diagnostics.traceback_parser import TracebackParser


class TestTracebackParser(unittest.TestCase):
    def setUp(self):
        self.parser = TracebackParser()

    def test_parse_key_error_traceback(self):
        sample_tb = """
Traceback (most recent call last):
  File "/app/main.py", line 145, in trigger_code_error
    execute_simulated_key_error()
  File "/app/main.py", line 110, in execute_simulated_key_error
    _ = user_account_balances["target_account_id"]
KeyError: 'target_account_id'
"""
        result = self.parser.parse(sample_tb)
        self.assertEqual(result.exception_type, "KeyError")
        self.assertEqual(result.exception_message, "'target_account_id'")
        self.assertEqual(len(result.frames), 2)
        self.assertIsNotNone(result.top_app_frame)
        self.assertEqual(result.top_app_frame.file_name, "main.py")
        self.assertEqual(result.top_app_frame.line_number, 110)
        self.assertEqual(result.top_app_frame.function_name, "execute_simulated_key_error")
        self.assertIn("target_account_id", result.top_app_frame.code_line)

    def test_parse_zero_division_traceback(self):
        sample_tb = """
Traceback (most recent call last):
  File "/app/worker.py", line 88, in compute_rate
    return total / count
ZeroDivisionError: division by zero
"""
        result = self.parser.parse(sample_tb)
        self.assertEqual(result.exception_type, "ZeroDivisionError")
        self.assertEqual(result.exception_message, "division by zero")
        self.assertEqual(len(result.frames), 1)
        self.assertEqual(result.top_app_frame.line_number, 88)

    def test_parse_empty_traceback(self):
        result = self.parser.parse("")
        self.assertEqual(result.exception_type, "UnknownError")
        self.assertEqual(len(result.frames), 0)


if __name__ == "__main__":
    unittest.main()
