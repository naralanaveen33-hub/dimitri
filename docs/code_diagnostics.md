# Dimitri — Application Code Diagnostics & Defect Analysis

> **Phase 5 Status:** Application Error Detection + Diagnosis (Completed)  
> **Mandatory Safety Rule:** Phase 5 does not modify source code, create Git commits, or trigger automated deployments.

---

## 1. Overview & Architecture

Phase 5 equips Dimitri with the cognitive ability to inspect, understand, classify, and diagnose application-level code exceptions. While Phase 4 handled infrastructure and container health restoration, Phase 5 isolates software defects from infrastructure failures.

```
┌─────────────────────────────────────────────────────────────┐
│                 Test Application (:8000)                    │
│      - Exception Interceptor (Middleware & Ring-Buffer)     │
└──────────────────────────────┬──────────────────────────────┘
                               │
               Application Exception Telemetry
                               │
┌──────────────────────────────▼──────────────────────────────┐
│                  Dimitri Diagnostics Subsystem              │
│  1. Evidence Collector (Traceback, app version, logs)       │
│  2. Traceback Parser (Extracts frames, file, line, func)    │
│  3. Secure Source Reader (Bounded ±10 lines context window) │
│  4. Error Classifier (Deterministic rule mapping)           │
│  5. Code Diagnosis Engine (Formulates structured dossier)   │
│  6. Repair Planner (Step-by-step actionable repair plan)    │
└──────────────────────────────┬──────────────────────────────┘
                               │
┌──────────────────────────────▼──────────────────────────────┐
│                    Incident State Machine                   │
│   DETECTED ──► DIAGNOSING ──► EVIDENCE_COLLECTED ──►        │
│   DIAGNOSIS_COMPLETE ──► REPAIR_PROPOSED ──►                │
│   WAITING_FOR_REPAIR (Awaiting human/future AI execution)   │
└─────────────────────────────────────────────────────────────┘
```

---

## 2. Diagnostics Pipeline Subsystems

### A. Traceback Parser (`agent/diagnostics/traceback_parser.py`)
- Analyzes raw Python tracebacks.
- Extracts `exception_type`, `exception_message`, and structured `StackFrame` objects.
- Identifies the top-most application frame, filtering out internal framework or standard library frames.

### B. Secure Source Code Reader (`agent/diagnostics/source_reader.py`)
- Retrieves a bounded context window (default: 10 lines before, 10 lines after the error line).
- **Security Boundary:**
  - Enforces canonical path verification strictly within `DIMITRI_APP_SOURCE_ROOT` (`/app_source:ro`).
  - Prohibits directory traversal (`../`).
  - Prohibits reading `.env`, private keys (`id_rsa`, `.pem`, `.key`), secrets, credentials, or SSH configuration.

### C. Deterministic Error Classifier (`agent/diagnostics/error_classifier.py`)
- Maps standard Python exceptions (`KeyError`, `TypeError`, `ValueError`, `IndexError`, `AttributeError`, `ZeroDivisionError`, `NameError`, `ImportError`, `RuntimeError`, `ConnectionError`, `TimeoutError`).
- Provides deterministic root causes and suggested remediation templates.
- Returns `DIAGNOSIS_UNCERTAIN` for unrecognized exceptions to prevent fabricated hypotheses.

### D. Confidence Scoring System
- **0.90 – 1.00 (High Confidence):** Deterministic pattern matches known failure mode (e.g. `KeyError`, `ZeroDivisionError`).
- **0.70 – 0.89 (Medium Confidence):** Recognized runtime or network exception with moderate context.
- **Below 0.70 (Low Confidence):** Unrecognized or ambiguous failure. Low-confidence diagnoses strictly block future automated patch application.

### E. Structured Proposed Repair Planner (`agent/diagnostics/repair_planner.py`)
- Derives concrete, step-by-step resolution actions (e.g., input guards, fallback handlers, unit regression tests).
- Explicitly flags whether code, dependency, or database schema changes are expected.
- Marks each plan with the safety notice: `PROPOSED REPAIR PLAN ONLY — NO AUTOMATIC APPLICATION PERMITTED IN PHASE 5`.

---

## 3. Incident Lifecycle Integration

For code errors, the incident state machine transitions through:

1. `DETECTED`: Exception detected via error buffer probe.
2. `DIAGNOSING`: Diagnosis workflow initiated.
3. `EVIDENCE_COLLECTED`: Forensic dossier compiled.
4. `DIAGNOSIS_COMPLETE`: Stack localized, root cause determined, confidence calculated.
5. `REPAIR_PROPOSED`: Repair plan generated and attached.
6. `WAITING_FOR_REPAIR`: Halts execution in a persistent, audited state awaiting human administrator review or future safe AI repair pipelines.

---

## 4. Preparation for Future AI & LLM Diagnostics

In `agent/diagnostics/diagnosis.py`, the `DiagnosticModelProtocol` interface is defined:
```python
class DiagnosticModelProtocol(abc.ABC):
    @abc.abstractmethod
    def diagnose(self, evidence: ErrorEvidence) -> CodeDiagnosis:
        raise NotImplementedError
```
This protocol ensures that future LLM-based diagnostic providers can be plugged in seamlessly without modifying the incident management state machine or SQLite persistence layers.
