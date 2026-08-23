"""
Unit tests for SourceCodeReader (Phase 5).
"""

import os
import sys
import tempfile
import unittest

AGENT_DIR = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
if AGENT_DIR not in sys.path:
    sys.path.insert(0, AGENT_DIR)

from diagnostics.source_reader import SourceCodeReader, SourceReaderSecurityError


class TestSourceCodeReader(unittest.TestCase):
    def setUp(self):
        self.temp_dir = tempfile.TemporaryDirectory()
        self.source_root = self.temp_dir.name
        self.reader = SourceCodeReader(source_root=self.source_root, context_window_lines=3)

        # Create a sample python file with 30 lines
        self.sample_file = os.path.join(self.source_root, "module.py")
        with open(self.sample_file, "w") as f:
            for i in range(1, 31):
                f.write(f"def line_{i}(): pass\n")

    def tearDown(self):
        self.temp_dir.cleanup()

    def test_bounded_context_window(self):
        ctx = self.reader.read_context("module.py", target_line=15)
        self.assertEqual(ctx.target_line, 15)
        # Window of 3 before and 3 after -> lines 12 to 18
        self.assertEqual(ctx.start_line, 12)
        self.assertEqual(ctx.end_line, 18)
        self.assertEqual(len(ctx.lines), 7)
        self.assertIn("15 | def line_15(): pass", ctx.formatted_snippet)
        self.assertIn(" > ", ctx.formatted_snippet)

    def test_boundary_start_of_file(self):
        ctx = self.reader.read_context("module.py", target_line=2)
        self.assertEqual(ctx.start_line, 1)
        self.assertEqual(ctx.end_line, 5)

    def test_boundary_end_of_file(self):
        ctx = self.reader.read_context("module.py", target_line=29)
        self.assertEqual(ctx.start_line, 26)
        self.assertEqual(ctx.end_line, 30)

    def test_nonexistent_file_raises_error(self):
        with self.assertRaises(FileNotFoundError):
            self.reader.read_context("does_not_exist.py", target_line=10)


if __name__ == "__main__":
    unittest.main()
