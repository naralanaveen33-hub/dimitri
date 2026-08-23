"""
Dimitri — Self-Healing Server (Phase 6)
Patch Generation & Validation Data Models
"""

import difflib
import time
from typing import Any, Dict, List, Optional
from pydantic import BaseModel, Field


class CodePatchProposal(BaseModel):
    """Structured proposal representing a candidate code patch formulated by an AI provider."""
    patch_id: str
    incident_id: str
    target_file: str
    original_content: str
    patched_content: str
    unified_diff: str = ""
    explanation: str
    confidence: float = 1.0
    created_at: float = Field(default_factory=time.time)
    provider_metadata: Dict[str, Any] = Field(default_factory=dict)

    def generate_diff(self) -> str:
        """Compute standard unified diff between original and patched contents."""
        orig_lines = self.original_content.splitlines(keepends=True)
        patched_lines = self.patched_content.splitlines(keepends=True)
        diff = difflib.unified_diff(
            orig_lines,
            patched_lines,
            fromfile=f"a/{self.target_file}",
            tofile=f"b/{self.target_file}",
        )
        self.unified_diff = "".join(diff)
        return self.unified_diff


class PatchValidationReport(BaseModel):
    """Comprehensive multi-stage security, syntax, and boundary validation audit."""
    is_valid: bool
    checks_passed: List[str] = Field(default_factory=list)
    errors: List[str] = Field(default_factory=list)
    warnings: List[str] = Field(default_factory=list)
    ast_valid: bool = False
    secrets_detected: List[str] = Field(default_factory=list)
    forbidden_tokens_detected: List[str] = Field(default_factory=list)
    diff_lines_count: int = 0
    timestamp: float = Field(default_factory=time.time)
