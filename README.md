# Dimitri — Self-Healing Server

> **Current Status:** Phase 5 (Application Error Detection + Diagnosis) Completed  
> **Target Platform:** Raspberry Pi 5 (Debian 12 Bookworm / Raspberry Pi OS 64-bit `aarch64`) & POSIX Compatible

---

## 1. What Dimitri Is

**Dimitri** is an automated, resilient, self-healing server infrastructure engine engineered primarily for edge and single-board computers like the **Raspberry Pi 5**. Dimitri provides operational continuity: monitoring system and containerized workload health, identifying anomalies, diagnosing root causes, and executing verified remediation steps with comprehensive audit trails.

---

## 2. Phased Roadmap Progress

- ✅ **Phase 1 (Foundation and Environment):** Baseline environment inspection, tooling, directory tree, status script.
- ✅ **Phase 2 (Test Application):** FastAPI test workload, containerization, controlled failure simulation.
- ✅ **Phase 3 (Monitoring and Observability):** Prometheus, Node Exporter, Grafana provisioning, host & app metrics.
- ✅ **Phase 4 (Incident Detection + Safe Infrastructure Recovery):** Autonomous self-healing daemon, Policy engine, Docker privilege isolation via recovery helper, SQLite ledger, Prometheus telemetry.
- ✅ **Phase 5 (Application Error Detection + Diagnosis):** Deterministic traceback parsing, bounded source code context extraction, exception classification, structured root-cause diagnosis, confidence scoring, repair plan generation, and Grafana code defect monitoring.

---

## 3. Core Architecture

```
Raspberry Pi 5 / Host Runtime
       │
       ├── Node Exporter (:9100) ──────┐
       │   (CPU, RAM, Disk, Net)       │
       │                               ▼
       ├── Dimitri Test App (:8000) ───► Prometheus (:9090) ──► Grafana (:3000)
       │   (/metrics, /test/error)     ▲                       ("Dimitri — System Health")
       │                               │
       ├── Dimitri Agent (:8001) ──────┘
       │   ├── Health Monitor & Anomaly Detector
       │   ├── Diagnostics Subsystem (Traceback, Source, Classifier, Planner)
       │   ├── Policy Gatekeeper (Strict Whitelist)
       │   └── Remediation Client (Recovery Helper Caller)
       │
       └── Recovery Helper (:8080) ──► Docker Daemon (Restarts Test App)
```

---

## 4. Phase 5 Capabilities

### A. Traceback Parsing & Frame Extraction
- Parses complex Python tracebacks, extracting exception types, error messages, and isolating application stack frames from standard library boilerplate.

### B. Secure Bounded Source Code Context
- Retrieves a limited window ($\pm 10$ lines) around the error line.
- Enforces strict canonical path verification inside `/app_source:ro`.
- Rejects path traversal (`../`) and sensitive files (`.env`, `id_rsa`, `.pem`, secrets).

### C. Deterministic Error Classification & Confidence
- Recognizes `KeyError`, `TypeError`, `ValueError`, `IndexError`, `AttributeError`, `ZeroDivisionError`, `NameError`, `ImportError`, `RuntimeError`, `ConnectionError`, `TimeoutError`.
- Assigns confidence scores ($0.0 - 1.0$) and marks unrecognized exceptions as `DIAGNOSIS_UNCERTAIN`.

### D. Structured Proposed Repair Plans
- Formulates actionable steps, dependency requirements, and database impacts without applying any modifications.

### E. Code Diagnostics Telemetry
- Prometheus metrics: `dimitri_code_errors_total`, `dimitri_code_diagnoses_total`, `dimitri_code_diagnoses_high_confidence_total`, `dimitri_code_diagnoses_low_confidence_total`.
- Grafana dashboard includes dedicated "APPLICATION CODE DIAGNOSTICS & DEFECTS" monitoring panels.

---

## 5. Security Guardrails

- ❌ **No automatic source code modification or live file patching.**
- ❌ **No live AI / LLM API calls.**
- ❌ **No automated Git commits or branch pushes.**
- ❌ **No production deployments.**
- ❌ **No Docker socket mounted into Dimitri agent.**
- ❌ **No privileged agent user (runs as UID 10001).**
- ❌ **Zero public internet port exposure (all 127.0.0.1 loopback only).**

---

## 6. Port Reference & Local Access

| Service | Port | Endpoint URL | Description |
| :--- | :--- | :--- | :--- |
| **Grafana** | `3000` | `http://127.0.0.1:3000` | Operational, Self-Healing & Code Diagnostics Dashboards |
| **Prometheus** | `9090` | `http://127.0.0.1:9090` | Telemetry Storage & Target Scrapers |
| **Dimitri Agent** | `8001` | `http://127.0.0.1:8001/metrics` | Self-Healing Daemon & Metrics |
| **Recovery Helper**| `8080` | `http://127.0.0.1:8080/` | Internal Isolated Recovery Interface |
| **Node Exporter** | `9100` | `http://127.0.0.1:9100/metrics` | Host System Metrics |
| **Dimitri Test App**| `8000` | `http://127.0.0.1:8000/` | Workload & Error Simulation |

---

## 7. Running the Test Suite

```bash
# Run all automated tests (31 unit & integration tests)
.venv/bin/python3 -m unittest discover -s tests -p "test_*.py" -v
.venv/bin/python3 -m unittest discover -s app/tests -p "test_*.py" -v
.venv/bin/python3 -m unittest discover -s agent/tests -p "test_*.py" -v
```
