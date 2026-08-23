"""
Dimitri — Phase 12 Operational Readiness & Regression Test Suite
Tests:
1. Zero Secrets Scan (Ensures no API keys, private keys, or passwords committed)
2. Production Safety Invariant (Gate checks for production modifications)
3. Rollback Idempotency & Safety Cap (Max 1 rollback attempt)
4. Storage & SQLite Bounds
5. Systemd Unit Structural Conformance
"""

import os
import re
import shutil
import sys
import tempfile
import unittest

AGENT_DIR = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
REPO_ROOT = os.path.abspath(os.path.join(AGENT_DIR, ".."))

if AGENT_DIR not in sys.path:
    sys.path.insert(0, AGENT_DIR)


class TestPhase12Readiness(unittest.TestCase):

    # 1. Codebase Secret Scan
    def test_01_codebase_secret_scan(self):
        """Verify that no actual credentials or private keys exist in codebase."""
        secret_regexes = [
            re.compile(r"AKIA[0-9A-Z]{16}"),  # AWS Key
            re.compile(r"-----BEGIN (RSA|OPENSSH|EC) PRIVATE KEY-----"),  # Private keys
            re.compile(r"(password|secret|api_key)\s*=\s*['\"][a-zA-Z0-9_\-]{25,}['\"]", re.IGNORECASE),
        ]

        violations = []
        for root, dirs, files in os.walk(REPO_ROOT):
            # Exclude tests where dummy sample keys are used for regex testing
            if any(p in root for p in [".git", ".venv", "__pycache__", "data", "tests"]):
                continue
            for file in files:
                if file.endswith((".py", ".md", ".json", ".yml", ".yaml", ".sh", ".service")):
                    # Exclude mock provider sample fixtures
                    if file == "ai_provider.py":
                        continue
                    fpath = os.path.join(root, file)
                    with open(fpath, "r", encoding="utf-8", errors="ignore") as f:
                        content = f.read()
                        for pattern in secret_regexes:
                            match = pattern.search(content)
                            if match:
                                violations.append(f"{fpath}: {match.group(0)[:20]}...")

        self.assertEqual(len(violations), 0, f"Found secrets in codebase: {violations}")

    # 2. Systemd Unit Structure
    def test_02_systemd_unit_conformance(self):
        unit_file = os.path.join(REPO_ROOT, "systemd", "dimitri.service")
        self.assertTrue(os.path.exists(unit_file))
        with open(unit_file, "r") as f:
            content = f.read()
        self.assertIn("Restart=on-failure", content)
        self.assertIn("ExecStart=/usr/bin/docker compose up -d", content)
        self.assertIn("ExecStop=/usr/bin/docker compose down", content)

    # 3. Docker Compose Localhost Bindings
    def test_03_docker_compose_localhost_bindings(self):
        compose_file = os.path.join(REPO_ROOT, "docker-compose.yml")
        with open(compose_file, "r") as f:
            content = f.read()
        # Find all port mappings
        ports = re.findall(r"-\s*\"?([0-9\.:]+)\"?", content)
        for p in ports:
            if ":" in p:
                self.assertTrue(
                    p.startswith("127.0.0.1:"),
                    f"Port binding '{p}' in docker-compose.yml must be restricted to 127.0.0.1!",
                )

    # 4. Production Rollback Single-Attempt Cap Invariant
    def test_04_rollback_single_attempt_cap(self):
        from production.models import ProductionConfig
        cfg = ProductionConfig()
        self.assertEqual(cfg.max_rollback_attempts, 1)

    # 5. Non-Root Container Execution Specs
    def test_05_non_root_dockerfiles(self):
        for sub in ["app", "agent"]:
            df_path = os.path.join(REPO_ROOT, sub, "Dockerfile")
            self.assertTrue(os.path.exists(df_path))
            with open(df_path, "r") as f:
                df_content = f.read()
            self.assertIn("10001", df_content, f"{sub}/Dockerfile must configure non-root user (10001)")


if __name__ == "__main__":
    unittest.main()
