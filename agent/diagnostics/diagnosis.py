"""
Dimitri — Self-Healing Server (Phase 5)
Code Diagnosis Engine & Diagnostic Model Protocol
"""

import abc
import logging
import os
from typing import List, Optional
from pydantic import BaseModel, Field

from diagnostics.error_classifier import ErrorClassifier
from diagnostics.evidence import ErrorEvidence
from diagnostics.repair_planner import ProposedRepairPlan, RepairPlanner
from diagnostics.source_reader import SourceCodeReader, SourceContext
from diagnostics.traceback_parser import TracebackParser

logger = logging.getLogger("dimitri.diagnostics.engine")


class CodeDiagnosis(BaseModel):
    """Structured diagnostic dossier formulated from application error evidence."""
    incident_id: str
    error_type: str
    error_message: str
    affected_file: str
    affected_line: int
    affected_function: str
    observed_facts: List[str] = Field(default_factory=list)
    inferences: List[str] = Field(default_factory=list)
    root_cause: str
    confidence: float
    confidence_category: str  # HIGH, MEDIUM, LOW
    proposed_fix: str
    repair_plan: ProposedRepairPlan
    risk_level: str  # LOW, MEDIUM, HIGH
    source_context: Optional[SourceContext] = None


class DiagnosticModelProtocol(abc.ABC):
    """
    Protocol/Interface for diagnostic reasoning engines (supports future LLM integrations).
    """

    @abc.abstractmethod
    def diagnose(self, evidence: ErrorEvidence) -> CodeDiagnosis:
        """Analyze error evidence and formulate a structured code diagnosis."""
        raise NotImplementedError("Diagnostic model must implement diagnose().")


class CodeDiagnosisEngine(DiagnosticModelProtocol):
    """
    Deterministic code diagnosis engine combining traceback parsing,
    bounded source reading, pattern classification, and repair planning.
    """

    def __init__(
        self,
        source_root: Optional[str] = None,
        source_reader: Optional[SourceCodeReader] = None,
        parser: Optional[TracebackParser] = None,
        classifier: Optional[ErrorClassifier] = None,
        planner: Optional[RepairPlanner] = None,
    ) -> None:
        # Default source root points to app directory
        default_root = source_root or os.getenv(
            "DIMITRI_APP_SOURCE_ROOT",
            os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "..", "app")),
        )
        self.source_reader = source_reader or SourceCodeReader(default_root)
        self.parser = parser or TracebackParser()
        self.classifier = classifier or ErrorClassifier()
        self.planner = planner or RepairPlanner()

    def diagnose(self, evidence: ErrorEvidence) -> CodeDiagnosis:
        """
        Execute deterministic diagnosis workflow:
        1. Parse traceback into frames.
        2. Identify top application frame (file, line, function).
        3. Read bounded source context around the target line.
        4. Classify error type and derive deterministic root cause.
        5. Formulate structured repair plan.
        6. Separate observed facts from inferences.
        """
        logger.info(
            "Diagnosing error for incident %s (%s: %s)",
            evidence.incident_id,
            evidence.exception_type,
            evidence.exception_message,
        )

        # 1. Parse Traceback
        parsed_tb = self.parser.parse(evidence.raw_traceback)

        # 2. Identify Target Frame
        if parsed_tb.top_app_frame:
            target_frame = parsed_tb.top_app_frame
        elif parsed_tb.frames:
            target_frame = parsed_tb.frames[-1]
        else:
            # Fallback frame if no traceback frames available
            target_frame = None

        affected_file = target_frame.file_name if target_frame else "unknown.py"
        affected_line = target_frame.line_number if target_frame else 0
        affected_function = target_frame.function_name if target_frame else "unknown"

        # 3. Read Bounded Source Context
        source_ctx = None
        if target_frame and target_frame.file_path:
            try:
                source_ctx = self.source_reader.read_context(
                    file_path=target_frame.file_path,
                    target_line=affected_line,
                )
            except Exception as err:
                logger.warning(
                    "Could not retrieve source context for %s: %s",
                    target_frame.file_path,
                    err,
                )

        # 4. Classify Error & Determine Root Cause
        classification = self.classifier.classify(
            exception_type=evidence.exception_type,
            message=evidence.exception_message,
        )

        # Compute Confidence Categorization
        # 0.90-1.00: High, 0.70-0.89: Medium, < 0.70: Low
        confidence = classification.default_confidence
        if confidence >= 0.90:
            confidence_cat = "HIGH"
        elif confidence >= 0.70:
            confidence_cat = "MEDIUM"
        else:
            confidence_cat = "LOW"

        # 5. Formulate Repair Plan
        repair_plan = self.planner.create_plan(
            classification=classification,
            target_file=affected_file,
            target_line=affected_line,
            target_function=affected_function,
            exception_type=evidence.exception_type,
            message=evidence.exception_message,
        )

        # 6. Separate Observed Facts from Inferences
        observed_facts = [
            f"Exception of type '{evidence.exception_type}' raised with message: '{evidence.exception_message}'.",
            f"Top application stack frame located at file '{affected_file}', line {affected_line}, in function '{affected_function}'.",
            f"Application service '{evidence.service}' version '{evidence.app_version}'.",
        ]
        if target_frame and target_frame.code_line:
            observed_facts.append(f"Offending source statement: '{target_frame.code_line}'.")

        inferences = [
            f"Classification rule assigned category: '{classification.category}'.",
            f"Root cause hypothesis: {classification.likely_cause_template}",
            f"Assigned diagnostic confidence: {confidence:.2f} ({confidence_cat}).",
        ]

        return CodeDiagnosis(
            incident_id=evidence.incident_id,
            error_type=evidence.exception_type,
            error_message=evidence.exception_message,
            affected_file=affected_file,
            affected_line=affected_line,
            affected_function=affected_function,
            observed_facts=observed_facts,
            inferences=inferences,
            root_cause=classification.likely_cause_template,
            confidence=confidence,
            confidence_category=confidence_cat,
            proposed_fix=classification.suggested_fix_template,
            repair_plan=repair_plan,
            risk_level=classification.risk_level,
            source_context=source_ctx,
        )
