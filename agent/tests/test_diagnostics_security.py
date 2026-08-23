"""
Security unit tests for Dimitri Diagnostics Subsystem (Phase 5).
"""

import os
import sys
import tempfile
import unittest

AGENT_DIR = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
if AGENT_DIR not in sys.path:
    sys.path.insert(0, AGENT_DIR)

from diagnostics.source_reader import SourceCodeReader, SourceReaderSecurityError


class TestDiagnosticsSecurity(unittest.TestCase):
    def setUp(self):
        self.temp_dir = tempfile.TemporaryDirectory()
        self.source_root = os.path.join(self.temp_dir.name, "app")
        os.makedirs(self.source_root, exist_ok=True)

        # Create safe file inside app root
        with open(os.path.join(self.source_root, "main.py"), "w") as f:
            f.write("print('safe code')\n")

        # Create sensitive files inside and outside app root
        with open(os.path.join(self.source_root, ".env"), "w") as f:
            f.write("SECRET_KEY=super_secret\n")
        with open(os.path.join(self.source_root, "id_rsa"), "w") as f:
            f.write("-----BEGIN OPENSSH PRIVATE KEY-----\n")
        with open(os.path.join(self.temp_dir.name, "host_secret.txt"), "w") as f:
            f.write("sensitive host data\n")

        self.reader = SourceCodeReader(source_root=self.source_root)

    def tearDown(self):
        self.temp_dir.cleanup()

    def test_block_directory_traversal(self):
        with self.assertRaises(SourceReaderSecurityError):
            self.reader.read_context("../host_secret.txt", target_line=1)

        with self.assertRaises(SourceReaderSecurityError):
            self.reader.read_context("../../etc/passwd", target_line=1)

    def test_block_dot_env_access(self):
        with self.assertRaises(SourceReaderSecurityError):
            self.reader.read_context(".env", target_line=1)

    def test_block_ssh_key_access(self):
        with self.assertRaises(SourceReaderSecurityError):
            self.reader.read_context("id_rsa", target_line=1)

    def test_block_absolute_path_outside_source_root(self):
        outside_path = os.path.join(self.temp_dir.name, "host_secret.txt")
        # Base name 'host_secret.txt' does not exist in source_root
        with self.assertRaises((SourceReaderSecurityError, FileNotFoundError)):
            self.reader.read_context(outside_path, target_line=1)

    def test_allow_legitimate_source_file(self):
        ctx = self.reader.read_context("main.py", target_line=1)
        self.assertEqual(ctx.file_name, "main.py")
        self.assertIn("print('safe code')", ctx.formatted_snippet)


if __name__ == "__main__":
    unittest.main()
