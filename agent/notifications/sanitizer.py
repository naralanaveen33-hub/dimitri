"""
Dimitri — Self-Healing Server (Phase 9)
Notification Secret & Credential Redaction Sanitizer
"""

import re
from typing import List, Pattern

SECRET_PATTERNS: List[tuple[Pattern[str], str]] = [
    # AWS Access Key
    (re.compile(r"(A3T[A-Z0-9]|AKIA|AGPA|AIDA|AROA|AIPA|ANPA|ANVA|ASIA)[A-Z0-9]{16}"), "[REDACTED_AWS_KEY]"),
    # Private Keys
    (re.compile(r"-----BEGIN[ A-Z0-9_-]+PRIVATE KEY-----[^\-]+-----END[ A-Z0-9_-]+PRIVATE KEY-----", re.DOTALL), "[REDACTED_PRIVATE_KEY]"),
    # Passwords & API Tokens in URLs/strings
    (re.compile(r"(password|passwd|pwd|secret|api_key|token|auth_token)\s*[:=]\s*['\"]?([^\s'\"]+)['\"]?", re.IGNORECASE), r"\1=[REDACTED_SECRET]"),
    # DB URLs with credentials
    (re.compile(r"(postgres|postgresql|mysql|redis|mongodb)://[^:]+:([^@]+)@", re.IGNORECASE), r"\1://[USER]:[REDACTED_PASSWORD]@"),
    # Bearer Tokens
    (re.compile(r"Bearer\s+[a-zA-Z0-9_\-\.]{15,}", re.IGNORECASE), "Bearer [REDACTED_BEARER_TOKEN]"),
    # Generic Hex / Base64 tokens
    (re.compile(r"(api[-_]?key|secret[-_]?key)\s*=\s*[a-zA-Z0-9_\-]{20,}", re.IGNORECASE), r"\1=[REDACTED_KEY]"),
]


class NotificationSanitizer:
    """Sanitizes text and stack traces to ensure zero credential/secret leakage in alerts."""

    @classmethod
    def sanitize(cls, text: str) -> str:
        """Apply all redaction rules to text."""
        if not text:
            return ""

        sanitized = str(text)
        for pattern, replacement in SECRET_PATTERNS:
            sanitized = pattern.sub(replacement, sanitized)

        return sanitized
