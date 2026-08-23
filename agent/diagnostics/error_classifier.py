"""
Dimitri — Self-Healing Server (Phase 5)
Deterministic Error Classifier & Pattern Recognizer
"""

from typing import Dict, Optional
from pydantic import BaseModel


class ErrorClassification(BaseModel):
    category: str
    likely_cause_template: str
    suggested_fix_template: str
    default_confidence: float
    risk_level: str  # LOW, MEDIUM, HIGH


# Deterministic classification rules for standard Python exceptions
KNOWN_ERROR_PATTERNS: Dict[str, ErrorClassification] = {
    "KeyError": ErrorClassification(
        category="MAPPING_LOOKUP_FAILURE",
        likely_cause_template="The code attempts to access dictionary key {msg} without verifying that it exists in the mapping.",
        suggested_fix_template="Validate the key existence before accessing it (e.g. use dict.get({msg}) or 'if key in dict:').",
        default_confidence=0.95,
        risk_level="LOW",
    ),
    "TypeError": ErrorClassification(
        category="TYPE_INCOMPATIBILITY",
        likely_cause_template="An operation or function was applied to an object of inappropriate type: {msg}.",
        suggested_fix_template="Enforce type validation or explicit type casting prior to executing the operation.",
        default_confidence=0.92,
        risk_level="LOW",
    ),
    "ValueError": ErrorClassification(
        category="INVALID_ARGUMENT_VALUE",
        likely_cause_template="A function received an argument with the right type but inappropriate value: {msg}.",
        suggested_fix_template="Add input sanity checks or wrap parsing logic in a try/except ValueError block.",
        default_confidence=0.90,
        risk_level="LOW",
    ),
    "IndexError": ErrorClassification(
        category="SEQUENCE_INDEX_OUT_OF_BOUNDS",
        likely_cause_template="The code attempts to index a sequence outside its valid range: {msg}.",
        suggested_fix_template="Verify sequence length before indexing (e.g. 'if len(seq) > idx:').",
        default_confidence=0.95,
        risk_level="LOW",
    ),
    "AttributeError": ErrorClassification(
        category="ATTRIBUTE_RESOLUTION_FAILURE",
        likely_cause_template="The code attempted to reference a non-existent attribute or method on an object: {msg}.",
        suggested_fix_template="Ensure the target object is properly instantiated and not None prior to accessing attributes.",
        default_confidence=0.92,
        risk_level="LOW",
    ),
    "ZeroDivisionError": ErrorClassification(
        category="ARITHMETIC_DIVISION_BY_ZERO",
        likely_cause_template="A division or modulo operation was executed with a divisor of zero: {msg}.",
        suggested_fix_template="Check that the divisor is non-zero before performing the division or provide a default fallback.",
        default_confidence=0.98,
        risk_level="LOW",
    ),
    "NameError": ErrorClassification(
        category="UNRESOLVED_SYMBOL_REFERENCE",
        likely_cause_template="A local or global name is referenced before being assigned: {msg}.",
        suggested_fix_template="Ensure the variable or function is defined and in scope prior to evaluation.",
        default_confidence=0.90,
        risk_level="LOW",
    ),
    "ImportError": ErrorClassification(
        category="MODULE_IMPORT_FAILURE",
        likely_cause_template="Failed to import module or submodule: {msg}.",
        suggested_fix_template="Verify package dependencies in requirements.txt and check for circular import dependencies.",
        default_confidence=0.90,
        risk_level="MEDIUM",
    ),
    "ModuleNotFoundError": ErrorClassification(
        category="MODULE_NOT_FOUND",
        likely_cause_template="The requested Python module could not be found: {msg}.",
        suggested_fix_template="Add the missing dependency to requirements.txt and rebuild the container environment.",
        default_confidence=0.92,
        risk_level="MEDIUM",
    ),
    "RuntimeError": ErrorClassification(
        category="GENERIC_RUNTIME_EXCEPTION",
        likely_cause_template="A runtime error condition was encountered during execution: {msg}.",
        suggested_fix_template="Inspect thread state, asynchronous locks, or execution conditions.",
        default_confidence=0.75,
        risk_level="MEDIUM",
    ),
    "ConnectionError": ErrorClassification(
        category="NETWORK_CONNECTION_FAILURE",
        likely_cause_template="A network connection or upstream service request failed: {msg}.",
        suggested_fix_template="Implement exponential backoff retry logic and verify upstream endpoint connectivity.",
        default_confidence=0.85,
        risk_level="LOW",
    ),
    "TimeoutError": ErrorClassification(
        category="OPERATION_TIMED_OUT",
        likely_cause_template="An I/O or network socket operation timed out: {msg}.",
        suggested_fix_template="Adjust timeout thresholds or implement asynchronous non-blocking polling.",
        default_confidence=0.85,
        risk_level="LOW",
    ),
}


class ErrorClassifier:
    """Classifies exception types and derives deterministic root causes."""

    def classify(self, exception_type: str, message: str) -> ErrorClassification:
        """
        Classify exception against known patterns. Returns DIAGNOSIS_UNCERTAIN if unrecognized.
        """
        clean_type = exception_type.strip()
        if clean_type in KNOWN_ERROR_PATTERNS:
            template = KNOWN_ERROR_PATTERNS[clean_type]
            msg_repr = f"'{message}'" if message else "(no message)"
            likely_cause = template.likely_cause_template.format(msg=msg_repr)
            suggested_fix = template.suggested_fix_template.format(msg=msg_repr)
            return ErrorClassification(
                category=template.category,
                likely_cause_template=likely_cause,
                suggested_fix_template=suggested_fix,
                default_confidence=template.default_confidence,
                risk_level=template.risk_level,
            )

        # Unrecognized error -> DIAGNOSIS_UNCERTAIN
        return ErrorClassification(
            category="DIAGNOSIS_UNCERTAIN",
            likely_cause_template=f"DIAGNOSIS_UNCERTAIN: Unrecognized exception type '{clean_type}': {message}. Insufficient deterministic pattern rules.",
            suggested_fix_template="A manual code review or advanced AI diagnostics is required.",
            default_confidence=0.35,  # Low confidence (< 0.70)
            risk_level="HIGH",
        )
