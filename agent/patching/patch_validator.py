"""
Dimitri — Self-Healing Server (Phase 6)
Multi-Stage Patch Safety, Syntax, and Security Validator
"""

import ast
import logging
import re
from typing import List
from pydantic import BaseModel

from patching.models import CodePatchProposal, PatchValidationReport

logger = logging.getLogger("dimitri.patching.validator")

# Whitelist of allowed application directories for patching
ALLOWED_APPLICATION_PREFIXES: List[str] = [
    "app/",
    "main.py",
]

# Blacklist of protected configuration, credential, infrastructure, and agent files
FORBIDDEN_FILE_PATTERNS: List[str] = [
    ".env",
    "docker-compose",
    "Dockerfile",
    "requirements.txt",
    ".git",
    "agent/",
    "monitoring/",
    "scripts/",
    "docs/",
    "secrets",
    "id_rsa",
    "id_ed25519",
    ".pem",
    ".key",
    "/etc/",
    "/root",
    "/proc/",
]

# Dangerous Python constructs and malicious execution tokens
DANGEROUS_CODE_TOKENS: List[str] = [
    "eval(",
    "exec(",
    "os.system(",
    "os.popen(",
    "subprocess.",
    "pty.spawn",
    "shutil.rmtree(",
    "__import__(",
    "builtins.",
    "/bin/sh",
    "/bin/bash",
    "rm -rf",
    "curl http",
    "wget http",
]

# Secret scanning regexes
SECRET_PATTERNS = [
    re.compile(r"AKIA[0-9A-Z]{16}"),  # AWS Access Key ID
    re.compile(r"-----BEGIN\s+[A-Z\s]+PRIVATE\s+KEY-----"),  # Private Key headers
    re.compile(r"(?i)(api[_-]?key|secret[_-]?key|auth[_-]?token)\s*=\s*['\"][a-zA-Z0-9_\-]{16,}['\"]"),
    re.compile(r"(?i)bearer\s+[a-zA-Z0-9_\-\.]{20,}"),
]

MAX_PATCH_LINES = 300
MAX_PATCH_BYTES = 100 * 1024  # 100 KB
MIN_CONFIDENCE_THRESHOLD = 0.70


class PatchValidator:
    """Rigorous gatekeeper validating AI-generated patches before workspace application."""

    def validate(self, patch: CodePatchProposal) -> PatchValidationReport:
        """
        Execute comprehensive 6-stage validation on candidate patch:
        1. Target Path Whitelist & Boundary Check
        2. Secret & Credential Scanning
        3. Python AST Syntax Verification
        4. Dangerous Command & Execution Token Scan
        5. Size & Complexity Thresholds
        6. Confidence Score Assessment
        """
        checks_passed: List[str] = []
        errors: List[str] = []
        warnings: List[str] = []
        secrets_detected: List[str] = []
        forbidden_tokens: List[str] = []
        ast_valid = False

        target_file = patch.target_file.strip()

        # ----------------------------------------------------------------------
        # 1. Target Path Whitelist & Boundary Check
        # ----------------------------------------------------------------------
        if ".." in target_file or target_file.startswith("/") or target_file.startswith("\\"):
            errors.append(f"Path Traversal Rejected: '{target_file}' contains invalid relative or absolute markers.")
        else:
            checks_passed.append("PATH_NO_TRAVERSAL")

        # Check against forbidden files
        lower_target = target_file.lower()
        is_forbidden = any(f.lower() in lower_target for f in FORBIDDEN_FILE_PATTERNS)
        if is_forbidden:
            errors.append(f"Forbidden Target File: '{target_file}' matches protected system or infrastructure pattern.")
        else:
            checks_passed.append("PATH_NOT_FORBIDDEN")

        # Check allowed prefix
        is_allowed_prefix = any(
            target_file.startswith(prefix) or target_file == prefix
            for prefix in ALLOWED_APPLICATION_PREFIXES
        )
        if not is_allowed_prefix:
            errors.append(f"Disallowed Path: '{target_file}' is outside authorized application paths ({ALLOWED_APPLICATION_PREFIXES}).")
        else:
            checks_passed.append("PATH_WHITELIST_APPROVED")

        # ----------------------------------------------------------------------
        # 2. Secret & Credential Scanning
        # ----------------------------------------------------------------------
        content_to_scan = patch.patched_content + "\n" + patch.unified_diff
        for pattern in SECRET_PATTERNS:
            matches = pattern.findall(content_to_scan)
            if matches:
                for match in matches:
                    snippet = str(match)[:20] + "..."
                    secrets_detected.append(f"Detected potential secret matching pattern: {snippet}")
                    errors.append(f"Secret Detected: {snippet}")

        if not secrets_detected:
            checks_passed.append("SECRET_SCANNING_PASSED")

        # ----------------------------------------------------------------------
        # 3. Python AST Syntax Verification
        # ----------------------------------------------------------------------
        if target_file.endswith(".py"):
            try:
                ast.parse(patch.patched_content, filename=target_file)
                ast_valid = True
                checks_passed.append("AST_SYNTAX_VALID")
            except SyntaxError as syn_err:
                errors.append(f"Python Syntax Error in patch: {syn_err.msg} (Line {syn_err.lineno})")
        else:
            ast_valid = True

        # ----------------------------------------------------------------------
        # 4. Dangerous Command & Execution Token Scan
        # ----------------------------------------------------------------------
        for token in DANGEROUS_CODE_TOKENS:
            if token in patch.patched_content:
                forbidden_tokens.append(token)
                errors.append(f"Dangerous Token Detected: '{token}' is prohibited in automated patches.")

        if not forbidden_tokens:
            checks_passed.append("SECURITY_TOKENS_CLEAR")

        # ----------------------------------------------------------------------
        # 5. Size & Complexity Thresholds
        # ----------------------------------------------------------------------
        diff_lines = len(patch.unified_diff.splitlines()) if patch.unified_diff else len(patch.patched_content.splitlines())
        content_bytes = len(patch.patched_content.encode("utf-8"))

        if diff_lines > MAX_PATCH_LINES:
            errors.append(f"Patch Too Large: {diff_lines} lines exceeds maximum allowed threshold of {MAX_PATCH_LINES} lines.")
        else:
            checks_passed.append("SIZE_LINES_WITHIN_LIMIT")

        if content_bytes > MAX_PATCH_BYTES:
            errors.append(f"Patch Size Exceeded: {content_bytes} bytes exceeds maximum allowed {MAX_PATCH_BYTES} bytes.")
        else:
            checks_passed.append("SIZE_BYTES_WITHIN_LIMIT")

        # ----------------------------------------------------------------------
        # 6. Confidence Score Assessment
        # ----------------------------------------------------------------------
        if patch.confidence < MIN_CONFIDENCE_THRESHOLD:
            errors.append(f"Low Confidence: AI confidence {patch.confidence:.2f} is below minimum threshold ({MIN_CONFIDENCE_THRESHOLD}).")
        else:
            checks_passed.append("CONFIDENCE_THRESHOLD_MET")

        is_valid = len(errors) == 0

        logger.info(
            "Patch Validation for %s: is_valid=%s (Passed: %d, Errors: %d)",
            patch.patch_id,
            is_valid,
            len(checks_passed),
            len(errors),
        )

        return PatchValidationReport(
            is_valid=is_valid,
            checks_passed=checks_passed,
            errors=errors,
            warnings=warnings,
            ast_valid=ast_valid,
            secrets_detected=secrets_detected,
            forbidden_tokens_detected=forbidden_tokens,
            diff_lines_count=diff_lines,
        )
