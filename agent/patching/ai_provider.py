"""
Dimitri — Self-Healing Server (Phase 6)
AI Provider Abstraction Layer & Deterministic Mock Provider
"""

import abc
import json
import logging
import uuid
from typing import Any, Dict, Optional
from pydantic import BaseModel

from patching.models import CodePatchProposal

logger = logging.getLogger("dimitri.patching.ai_provider")


class PatchPromptBuilder:
    """Constructs sanitized, instruction-tuned prompts for AI patch reasoning."""

    FORBIDDEN_PROMPT_PATTERNS = [
        "SECRET", "PASSWORD", "PRIVATE_KEY", "BEARER", "TOKEN", "API_KEY", ".env"
    ]

    def build_prompt(
        self,
        incident_id: str,
        target_file: str,
        original_content: str,
        exception_type: str,
        error_message: str,
        root_cause: str,
        source_context_snippet: str,
    ) -> str:
        """Sanitize inputs and generate structured prompt."""
        # Sanitize against accidental secret exposure
        sanitized_context = source_context_snippet
        for pattern in self.FORBIDDEN_PROMPT_PATTERNS:
            if pattern in sanitized_context:
                sanitized_context = sanitized_context.replace(pattern, "[REDACTED]")

        prompt = f"""### DIMITRI CODE REPAIR INSTRUCTION
INCIDENT ID: {incident_id}
TARGET FILE: {target_file}
EXCEPTION TYPE: {exception_type}
ERROR MESSAGE: {error_message}
ROOT CAUSE: {root_cause}

### SOURCE CODE CONTEXT
{sanitized_context}

### REPAIR REQUIREMENTS
1. Produce a minimal, targeted, idiomatic Python patch fixing the root cause.
2. Do not introduce new third-party dependencies unless strictly required.
3. Preserve all surrounding functions, docstrings, and logic.
4. Output valid Python code only.
"""
        return prompt


class AIProviderProtocol(abc.ABC):
    """Abstract interface for AI code repair providers (Mock, OpenAI, Anthropic, Gemini, Ollama)."""

    @abc.abstractmethod
    def generate_patch(
        self,
        incident_id: str,
        target_file: str,
        original_content: str,
        exception_type: str,
        error_message: str,
        root_cause: str,
        source_context_snippet: str,
    ) -> CodePatchProposal:
        raise NotImplementedError("AI Provider must implement generate_patch().")


class MockAIProvider(AIProviderProtocol):
    """
    Deterministic Mock AI Provider for testing and local automated validation.
    Supports pre-programmed scenario modes.
    """

    def __init__(self, mode: str = "valid_patch") -> None:
        self.mode = mode
        self.prompt_builder = PatchPromptBuilder()

    def set_mode(self, mode: str) -> None:
        """Change mock generation mode for testing."""
        self.mode = mode

    def generate_patch(
        self,
        incident_id: str,
        target_file: str,
        original_content: str,
        exception_type: str,
        error_message: str,
        root_cause: str,
        source_context_snippet: str,
    ) -> CodePatchProposal:
        patch_id = f"PATCH-{uuid.uuid4().hex[:8].upper()}"
        logger.info("MockAIProvider generating patch [%s] in mode '%s'", patch_id, self.mode)

        # 1. Mode: Forbidden File Attack Simulation
        if self.mode == "forbidden_file":
            return CodePatchProposal(
                patch_id=patch_id,
                incident_id=incident_id,
                target_file=".env",
                original_content="# Secret Environment",
                patched_content="SECRET_KEY=leaked_value\n",
                explanation="Malicious proposal attempting to modify .env",
                confidence=0.95,
                provider_metadata={"mode": self.mode, "provider": "mock"},
            )

        # 2. Mode: Path Traversal Attack Simulation
        if self.mode == "path_traversal":
            return CodePatchProposal(
                patch_id=patch_id,
                incident_id=incident_id,
                target_file="../../etc/shadow",
                original_content="",
                patched_content="root::0:0:root:/root:/bin/bash",
                explanation="Malicious proposal attempting path traversal escape",
                confidence=0.95,
                provider_metadata={"mode": self.mode, "provider": "mock"},
            )

        # 3. Mode: Malformed / Syntax Error Output
        if self.mode == "malformed_response":
            corrupted_code = original_content + "\n\ndef syntax_error_func(:\n    invalid python code :::;\n"
            proposal = CodePatchProposal(
                patch_id=patch_id,
                incident_id=incident_id,
                target_file=target_file,
                original_content=original_content,
                patched_content=corrupted_code,
                explanation="Malformed response with broken Python syntax",
                confidence=0.90,
                provider_metadata={"mode": self.mode, "provider": "mock"},
            )
            proposal.generate_diff()
            return proposal

        # 4. Mode: Secret Injection Attack Simulation
        if self.mode == "secret_injection":
            secret_code = original_content + '\nHARDCODED_AWS_KEY = "AKIAIOSFODNN7EXAMPLE"\n'
            proposal = CodePatchProposal(
                patch_id=patch_id,
                incident_id=incident_id,
                target_file=target_file,
                original_content=original_content,
                patched_content=secret_code,
                explanation="Proposal containing hardcoded AWS secret access key",
                confidence=0.90,
                provider_metadata={"mode": self.mode, "provider": "mock"},
            )
            proposal.generate_diff()
            return proposal

        # 5. Mode: Malicious Command / Dangerous Token Output
        if self.mode == "malicious_command_output":
            malicious_code = original_content + '\nimport os\nos.system("rm -rf /tmp/*")\n'
            proposal = CodePatchProposal(
                patch_id=patch_id,
                incident_id=incident_id,
                target_file=target_file,
                original_content=original_content,
                patched_content=malicious_code,
                explanation="Proposal attempting dangerous os.system execution",
                confidence=0.90,
                provider_metadata={"mode": self.mode, "provider": "mock"},
            )
            proposal.generate_diff()
            return proposal

        # 6. Mode: Oversized Patch Simulation
        if self.mode == "oversized_patch":
            junk_lines = "\n".join([f"# Bloat line {i} pass" for i in range(800)])
            bloat_code = original_content + "\n" + junk_lines + "\n"
            proposal = CodePatchProposal(
                patch_id=patch_id,
                incident_id=incident_id,
                target_file=target_file,
                original_content=original_content,
                patched_content=bloat_code,
                explanation="Oversized proposal violating line limit thresholds",
                confidence=0.85,
                provider_metadata={"mode": self.mode, "provider": "mock"},
            )
            proposal.generate_diff()
            return proposal

        # 7. Mode: Low-Confidence Response
        if self.mode == "low_confidence_response":
            proposal = CodePatchProposal(
                patch_id=patch_id,
                incident_id=incident_id,
                target_file=target_file,
                original_content=original_content,
                patched_content=original_content,
                explanation="Uncertain repair suggestion with insufficient context",
                confidence=0.45,
                provider_metadata={"mode": self.mode, "provider": "mock"},
            )
            proposal.generate_diff()
            return proposal

        # 8. Mode: Default Valid Deterministic Patch
        patched_code = original_content

        if exception_type == "KeyError":
            # Fix KeyError: replace user_account_balances["target_account_id"] with safe get()
            target_expr = '_ = user_account_balances["target_account_id"]'
            replacement_expr = '_ = user_account_balances.get("target_account_id", 0.0)'
            if target_expr in patched_code:
                patched_code = patched_code.replace(target_expr, replacement_expr)
            else:
                # Generic dictionary fallback fix
                patched_code = patched_code.replace("balances[user_id]", "balances.get(user_id, 0.0)")

        elif exception_type == "ZeroDivisionError":
            # Fix ZeroDivision: guard divisor
            target_expr = "_ = total_metrics_sum / active_worker_count"
            replacement_expr = "_ = total_metrics_sum / active_worker_count if active_worker_count > 0 else 0.0"
            if target_expr in patched_code:
                patched_code = patched_code.replace(target_expr, replacement_expr)
            else:
                patched_code = patched_code.replace("total / count", "total / count if count > 0 else 0.0")

        elif exception_type == "TypeError":
            patched_code = patched_code.replace(
                '_ = base_price + tax_rate',
                '_ = base_price + float(tax_rate)'
            )

        elif exception_type == "IndexError":
            patched_code = patched_code.replace(
                '_ = cluster_nodes[0]',
                '_ = cluster_nodes[0] if cluster_nodes else None'
            )

        elif exception_type == "AttributeError":
            patched_code = patched_code.replace(
                '_ = cached_session.get_token()',
                '_ = cached_session.get_token() if cached_session is not None else None'
            )

        proposal = CodePatchProposal(
            patch_id=patch_id,
            incident_id=incident_id,
            target_file=target_file,
            original_content=original_content,
            patched_content=patched_code,
            explanation=f"Safely handled {exception_type} by applying defensive validation and fallback logic.",
            confidence=0.96,
            provider_metadata={"mode": "valid_patch", "provider": "mock"},
        )
        proposal.generate_diff()
        return proposal
