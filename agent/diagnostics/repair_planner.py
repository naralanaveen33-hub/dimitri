"""
Dimitri — Self-Healing Server (Phase 5)
Structured Repair Plan Generator

IMPORTANT GOVERNANCE NOTICE:
Plans formulated by this module are PROPOSED ONLY.
Under no circumstances are these steps applied automatically in Phase 5.
"""

from typing import List, Optional
from pydantic import BaseModel, Field

from diagnostics.error_classifier import ErrorClassification


class ProposedRepairPlan(BaseModel):
    """Structured proposal for resolving an identified code defect."""
    target_file: str
    target_line: int
    target_function: str
    steps: List[str] = Field(default_factory=list)
    requires_code_change: bool = True
    requires_dependency_change: bool = False
    requires_database_change: bool = False
    safety_disclaimer: str = (
        "PROPOSED REPAIR PLAN ONLY — NO AUTOMATIC APPLICATION PERMITTED IN PHASE 5."
    )


class RepairPlanner:
    """Generates structured repair steps based on error diagnostics."""

    def create_plan(
        self,
        classification: ErrorClassification,
        target_file: str,
        target_line: int,
        target_function: str,
        exception_type: str,
        message: str,
    ) -> ProposedRepairPlan:
        """
        Derive an actionable, step-by-step remediation plan for the diagnosed issue.
        """
        steps: List[str] = []
        requires_dep = False
        requires_db = False

        if classification.category == "DIAGNOSIS_UNCERTAIN":
            steps = [
                f"Isolate and reproduce the unhandled '{exception_type}' in a local test environment.",
                f"Inspect execution flow in '{target_file}' at line {target_line} (function '{target_function}').",
                "Collect full application debug logs and heap state.",
                "Formulate a localized patch with comprehensive error handling.",
                "Execute the complete automated unit and regression test suite.",
            ]
        elif exception_type in ("ImportError", "ModuleNotFoundError"):
            requires_dep = True
            steps = [
                f"Identify the missing module required by '{target_file}'.",
                "Add the required dependency package and pinned version to requirements.txt.",
                "Rebuild the container image artifact in an isolated sandbox.",
                "Run test suite to verify module resolution.",
            ]
        elif exception_type == "KeyError":
            steps = [
                f"Inspect dictionary access in '{target_file}' at line {target_line}.",
                f"Add key existence validation or use safe dictionary retrieval (e.g. .get()).",
                f"Handle missing key fallback gracefully in function '{target_function}'.",
                "Add a unit test verifying both present and missing key execution paths.",
                "Run full automated test suite to confirm zero regressions.",
            ]
        elif exception_type == "ZeroDivisionError":
            steps = [
                f"Inspect arithmetic division operation in '{target_file}' at line {target_line}.",
                "Add explicit guard condition checking that divisor != 0 before dividing.",
                "Define fallback or default value when denominator is zero.",
                "Add unit test testing zero and non-zero denominator scenarios.",
                "Run full automated test suite.",
            ]
        elif exception_type == "TypeError":
            steps = [
                f"Verify input argument types in '{target_file}' line {target_line}.",
                "Add explicit type conversion or validate input schema with Pydantic.",
                "Add unit test with varied input types.",
                "Run full automated test suite.",
            ]
        elif exception_type == "IndexError":
            steps = [
                f"Check sequence length before indexing in '{target_file}' line {target_line}.",
                "Add boundary check 'if len(seq) > index:' or default handling for empty sequences.",
                "Add unit test for empty and populated sequence inputs.",
                "Run full automated test suite.",
            ]
        elif exception_type == "AttributeError":
            steps = [
                f"Verify object instantiation in '{target_file}' at line {target_line}.",
                "Check for None or missing attribute before accessing method.",
                "Add unit test for uninitialized or None object state.",
                "Run full automated test suite.",
            ]
        else:
            steps = [
                f"Review root cause '{classification.likely_cause_template}' in '{target_file}'.",
                f"Apply suggested fix: '{classification.suggested_fix_template}'.",
                "Add regression unit tests.",
                "Execute complete test suite in isolated workspace.",
            ]

        return ProposedRepairPlan(
            target_file=target_file,
            target_line=target_line,
            target_function=target_function,
            steps=steps,
            requires_code_change=True,
            requires_dependency_change=requires_dep,
            requires_database_change=requires_db,
        )
