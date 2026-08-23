"""
Dimitri — Self-Healing Server (Phase 5)
Secure Bounded Source Code Context Reader
"""

import logging
import os
from typing import List, Optional, Tuple
from pydantic import BaseModel, Field

logger = logging.getLogger("dimitri.diagnostics.source_reader")

# Strict blacklist of sensitive file names and extensions (defense in depth)
FORBIDDEN_FILE_PATTERNS: List[str] = [
    ".env",
    "secret",
    "password",
    "credential",
    "id_rsa",
    "id_ed25519",
    "id_dsa",
    ".pem",
    ".key",
    ".p12",
    ".pfx",
    "authorized_keys",
    "known_hosts",
    "/etc/",
    "/proc/",
    "/sys/",
    "/var/run/",
    "/root",
]


class SourceContext(BaseModel):
    """Represents a limited, bounded source window around an affected line."""
    file_path: str
    file_name: str
    target_line: int
    start_line: int
    end_line: int
    lines: List[Tuple[int, str]] = Field(default_factory=list)
    formatted_snippet: str


class SourceReaderSecurityError(Exception):
    """Raised when an illegal or out-of-bounds source file access is attempted."""
    pass


class SourceCodeReader:
    """Safely retrieves bounded source code context within authorized application root."""

    def __init__(self, source_root: str, context_window_lines: int = 10) -> None:
        self.source_root = os.path.realpath(source_root)
        self.context_window_lines = max(1, min(context_window_lines, 50))

    def _validate_path(self, relative_or_absolute_path: str) -> str:
        """
        Validate and resolve target file path against security rules.
        Rejects directory traversal, sensitive files, and out-of-boundary access.
        """
        raw_path = relative_or_absolute_path.strip()

        # 1. Check for directory traversal injection tokens
        if ".." in raw_path:
            msg = f"Directory traversal attempt blocked: '{raw_path}'"
            logger.critical("Security Violation: %s", msg)
            raise SourceReaderSecurityError(msg)

        # 2. Check forbidden sensitive patterns
        lower_path = raw_path.lower()
        for forbidden in FORBIDDEN_FILE_PATTERNS:
            if forbidden in lower_path:
                msg = f"Access to sensitive file pattern '{forbidden}' blocked: '{raw_path}'"
                logger.critical("Security Violation: %s", msg)
                raise SourceReaderSecurityError(msg)

        # 3. Resolve canonical absolute path
        if os.path.isabs(raw_path):
            # If path points to inside container /app/main.py, check if it maps to source_root
            if raw_path.startswith(self.source_root):
                resolved_path = os.path.realpath(raw_path)
            else:
                # If path is e.g. /app/main.py and source_root is /Users/.../app, resolve basename within source_root
                base_name = os.path.basename(raw_path)
                candidate = os.path.join(self.source_root, base_name)
                resolved_path = os.path.realpath(candidate)
        else:
            resolved_path = os.path.realpath(os.path.join(self.source_root, raw_path))

        # 4. Strict Boundary Check: resolved path MUST be inside source_root
        common_prefix = os.path.commonpath([self.source_root, resolved_path])
        if common_prefix != self.source_root:
            msg = f"Path '{raw_path}' escapes authorized source root '{self.source_root}'"
            logger.critical("Security Boundary Violation: %s", msg)
            raise SourceReaderSecurityError(msg)

        # 5. File existence and type check
        if not os.path.exists(resolved_path) or not os.path.isfile(resolved_path):
            msg = f"Target file does not exist or is not a regular file: '{resolved_path}'"
            logger.warning(msg)
            raise FileNotFoundError(msg)

        return resolved_path

    def read_context(self, file_path: str, target_line: int) -> SourceContext:
        """
        Read a bounded context window around target_line (default: -10 to +10 lines).
        """
        canonical_path = self._validate_path(file_path)
        file_name = os.path.basename(canonical_path)

        with open(canonical_path, "r", encoding="utf-8", errors="replace") as f:
            all_lines = f.readlines()

        total_lines = len(all_lines)
        if total_lines == 0:
            return SourceContext(
                file_path=canonical_path,
                file_name=file_name,
                target_line=target_line,
                start_line=1,
                end_line=1,
                lines=[],
                formatted_snippet="<EMPTY FILE>",
            )

        clamped_target = max(1, min(target_line, total_lines))
        start_line = max(1, clamped_target - self.context_window_lines)
        end_line = min(total_lines, clamped_target + self.context_window_lines)

        context_lines: List[Tuple[int, str]] = []
        snippet_parts: List[str] = []

        for line_num in range(start_line, end_line + 1):
            raw_content = all_lines[line_num - 1].rstrip("\r\n")
            context_lines.append((line_num, raw_content))
            prefix = " > " if line_num == clamped_target else "   "
            snippet_parts.append(f"{prefix}{line_num:4d} | {raw_content}")

        formatted_snippet = "\n".join(snippet_parts)

        return SourceContext(
            file_path=canonical_path,
            file_name=file_name,
            target_line=clamped_target,
            start_line=start_line,
            end_line=end_line,
            lines=context_lines,
            formatted_snippet=formatted_snippet,
        )
