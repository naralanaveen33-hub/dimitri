# Dimitri — Self-Healing Server

> **Current Status:** Phase 6 (AI-Assisted Code Patch Generation & Validation) Completed  
> **Target Platform:** Raspberry Pi 5 (Debian 12 Bookworm / Raspberry Pi OS 64-bit `aarch64`) & POSIX Compatible

---

## 1. What Dimitri Is

**Dimitri** is an automated, resilient, self-healing server infrastructure and application repair engine engineered primarily for edge and single-board computers like the **Raspberry Pi 5**. Dimitri provides operational continuity: monitoring system and containerized workload health, identifying anomalies, diagnosing root causes, formulating sandboxed AI code patches, and executing verified remediation steps with comprehensive audit trails.

---

## 2. Phased Roadmap Progress

- ✅ **Phase 1 (Foundation and Environment):** Baseline environment inspection, tooling, directory tree, status script.
- ✅ **Phase 2 (Test Application):** FastAPI test workload, containerization, controlled failure simulation.
- ✅ **Phase 3 (Monitoring and Observability):** Prometheus, Node Exporter, Grafana provisioning, host & app metrics.
- ✅ **Phase 4 (Incident Detection + Safe Infrastructure Recovery):** Autonomous self-healing daemon, Policy engine, Docker privilege isolation via recovery helper, SQLite ledger, Prometheus telemetry.
- ✅ **Phase 5 (Application Error Detection + Diagnosis):** Deterministic traceback parsing, bounded source code context extraction, exception classification, structured root-cause diagnosis, confidence scoring, repair plan generation, and Grafana code defect monitoring.
- ✅ **Phase 6 (AI-Assisted Code Patch Generation):** AI provider abstraction (`MockAIProvider` with 8 security test modes), multi-stage patch validator (path whitelist, secret scanning, Python AST syntax, dangerous token filtering, size limits), Git ephemeral workspace manager, and isolated branch commit (`fix/incident-INC-YYYY-NNNNNN`).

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
       │   ├── Patching Subsystem (AI Provider, Multi-Stage Validator, Git Workspaces)
       │   ├── Policy Gatekeeper (Strict Whitelist)
       │   └── Remediation Client (Recovery Helper Caller)
       │
       └── Recovery Helper (:8080) ──► Docker Daemon (Restarts Test App)
```

---

## 4. Phase 6 AI Patch Generation Capabilities

### A. AI Provider Abstraction
- `AIProviderProtocol` and deterministic `MockAIProvider` with 8 security test scenarios (`valid_patch`, `malformed_response`, `forbidden_file`, `path_traversal`, `secret_injection`, `oversized_patch`, `malicious_command_output`, `low_confidence_response`).

### B. Multi-Stage Patch Validator
- **Path Whitelist & Traversal Guard**: Permits only `app/` files; blocks `.env`, `docker-compose.yml`, `agent/`, `.git/`, and `../`.
- **Secret Scanning**: Rejects AWS keys, private keys, authorization tokens, passwords.
- **Python AST Check**: Verifies syntax using `ast.parse()`.
- **Security Token Filter**: Prohibits `eval`, `exec`, `os.system`, `subprocess`, `shutil.rmtree`, shell commands.
- **Scope & Size Limits**: Max 300 modified lines, max 100 KB.
- **Confidence Assessment**: Requires $\ge 0.70$ confidence score.

### C. Git Ephemeral Workspace Manager
- Commits proposed patches strictly on isolated branches (`fix/incident-INC-YYYY-NNNNNN`) in sandboxed worktrees.
- Base `main` branch and live production source files remain **completely untouched**.

---

## 5. Security Guardrails

- ❌ **No modification of production source files.**
- ❌ **No checkout or modification of `main` branch.**
- ❌ **No automated merging or remote pushes.**
- ❌ **No live AI / LLM API calls.**
- ❌ **No production deployments or container restarts for code patches.**
- ❌ **No Docker socket mounted into Dimitri agent.**
- ❌ **No privileged agent user (runs as UID 10001).**
- ❌ **Zero public internet port exposure (all 127.0.0.1 loopback only).**

---

## 6. Running the Test Suite

```bash
# Run all automated tests (48 unit & integration tests)
.venv/bin/python3 -m unittest discover -s tests -p "test_*.py" -v
.venv/bin/python3 -m unittest discover -s app/tests -p "test_*.py" -v
.venv/bin/python3 -m unittest discover -s agent/tests -p "test_*.py" -v
```
