# Dimitri — Autonomous Self-Healing Server Platform

Dimitri is an autonomous self-healing platform engineered for edge single-board computers (specifically the **Raspberry Pi 5 / ARM64 Linux**) as well as standard POSIX and cloud development environments. Dimitri monitors applications, detects infrastructure and code failures, diagnoses root causes, formulates AI-assisted repair patches, validates patches in isolated sandboxes, executes controlled staging and canary rollouts, and automatically rolls back unsafe releases.

---

## 1. What Dimitri Does & Problems It Solves

Modern edge deployments and autonomous servers often suffer from unhandled exceptions, memory leaks, container panics, or accidental deployment regressions that cause prolonged downtime when human engineers are offline.

**Dimitri solves this by providing dual self-healing engines:**
1. **Infrastructure Self-Healing**: Detects unresponsive containers or crashed processes and performs controlled, whitelist-bounded container restarts via an isolated recovery daemon.
2. **Application Code Repair Pipeline**: Detects unhandled exceptions, extracts bounded source code context, classifies errors, formulates minimal syntactic code patches via an AI provider interface, validates them through AST security checks and sandbox Docker builds, deploys to staging, runs canary verifications, and manages single-attempt automatic rollbacks.
3. **Dual-Level Incident Communication**: Sends responsive HTML and plain-text emails that explain the incident in simple non-technical terms at the top (answering 7 core questions) while providing deep forensic telemetry and diffs below.

---

## 2. Architecture Overview

```text
                         ┌──────────────────────┐
                         │       Grafana        │
                         │   Visualization      │
                         └──────────┬───────────┘
                                    │
                         ┌──────────▼───────────┐
                         │     Prometheus       │
                         │ Metrics + Monitoring  │
                         └──────────┬───────────┘
                                    │
                                    ▼
                         ┌──────────────────────┐
                         │       DIMITRI        │
                         │  Detection + Agent   │
                         └──────────┬───────────┘
                                    │
                    ┌───────────────┼────────────────┐
                    │               │                │
                    ▼               ▼                ▼
              Infrastructure    Application       Dual-Level
                 Failure           Error         Email Alerts
                    │               │
                    ▼               ▼
              Safe Recovery      Diagnosis
                                    │
                                    ▼
                               AI Patch
                                    │
                                    ▼
                               Validation
                                    │
                                    ▼
                                Sandbox
                                    │
                                    ▼
                                Staging
                                    │
                                    ▼
                                Canary
                                    │
                                    ▼
                               Production
                                    │
                              ┌─────┴─────┐
                              ▼           ▼
                           Healthy     Failure
                              │           │
                              ▼           ▼
                           Success     Rollback
```

---

## 3. Core Capabilities by Subsystem

### A. Infrastructure Self-Healing
- Periodically probes application endpoints (e.g. `/health`).
- When degradation or HTTP 500/503 is detected, dispatches a scoped restart request to the minimal, privileged `recovery-helper` on port `8080`.
- Verifies post-restart health within a configured stability window.

### B. Application Error Diagnosis
- Deterministically parses tracebacks into structured frames, isolating user application code from standard library internals.
- Retrieves bounded context lines ($\pm 10$ lines) from the read-only mounted application source directory (`/app_source:ro`).
- Classifies exceptions (e.g., `KeyError`, `ZeroDivisionError`, `TypeError`, `ValueError`, `IndexError`, `AttributeError`) and assigns confidence scores.

### C. AI-Assisted Code Patch Formulation
- Generates targeted patch proposals via `AIProviderProtocol` (supporting mock test providers or live AI backends).
- Applies proposed diffs strictly within isolated, ephemeral Git workspace branches (`fix/incident-INC-YYYY-NNNNNN`).
- Enforces strict security validation: path traversal prevention, zero secret leaks, Python AST syntax verification, prohibited token blocking (`eval`, `exec`, `os.system`), and patch size bounds ($\le 300$ lines, $\le 100$ KB).

### D. Multi-Stage Sandbox Validation
- Executes AST static checks, defect reproducer tests, and regression test suites.
- Builds an isolated Docker image in a disposable sandbox container.
- Verifies application `/health` and integration stability prior to accepting the patch.

### E. Controlled Staging Deployment & Automatic Rollback
- Generates immutable versioned tags (`dimitri-app:repair-inc-YYYY-NNNNNN-<commit>`).
- Deploys candidate to staging on port `8100` and monitors error rates and latency.
- If staging tests or health probes fail, automatically restores the previous known-good image.

### F. Autonomy Hierarchy & HMAC Cryptographic Approvals
- Enforces 5 configurable autonomy levels:
  - **Level 1 (Observe Only)**: Monitoring and alerting only.
  - **Level 2 (Infrastructure Auto-Recovery - Default Safe)**: Automatic container restarts.
  - **Level 3 (Sandbox Validation)**: Autonomous patch generation and sandbox testing.
  - **Level 4 (Staging Deployment)**: Autonomous deployment to staging port `8100`.
  - **Level 5 (Production Deployment)**: Canary validation and production rollout.
- Sensitive actions exceeding configured policy require time-limited HMAC-SHA256 authorization tokens.

### G. Controlled Production Canary & Automatic Rollback
- Multi-gate production deployment engine: Autonomy Level 5 + Feature Flag + Staging Prerequisite + DB Safety Check + HMAC Token + Image Digest Pinning + Mutual Exclusion Lock + Pre-Deployment Snapshot.
- Runs an isolated canary container on port `8101`.
- Promotes verified candidate to production port `8000`.
- If production stability checks fail, executes a single-attempt automatic rollback to the snapshot image.

### H. Dual-Level Email Notifications & Incident Communication
- Delivers responsive HTML and structured plain-text emails answering the 7 core questions in order:
  1. *What happened?*
  2. *Why did it happen?*
  3. *What was affected?*
  4. *What changed?*
  5. *What did Dimitri do?*
  6. *What is the current state?*
  7. *Do I need to do anything?*
- Features accessible status badges (`[ RESOLVED ]`, `[ CODE ERROR DETECTED ]`, `[ ACTION REQUIRED ]`, `[ ROLLBACK SUCCESSFUL ]`, `[ CRITICAL ]`), visual timelines, change matrices, and sanitized forensic diffs.

---

## 4. Raspberry Pi 5 & Systemd Deployment Guide

### Prerequisites on Raspberry Pi 5
- **Hardware**: Raspberry Pi 5 Model B (4GB or 8GB RAM).
- **OS**: Raspberry Pi OS 64-bit (Debian 12 Bookworm, kernel 6.6+ `aarch64`).
- **Software**: Docker Engine 26+ and Docker Compose v2.

### Step 1: Clone and Configure
```bash
git clone https://github.com/naralanaveen33-hub/dimitri.git /opt/dimitri
cd /opt/dimitri
cp .env.example .env
```

### Step 2: Launch Stack
```bash
# Start all 6 core services natively on ARM64
docker compose up -d --build

# Verify container health
docker compose ps
```

### Step 3: Enable Systemd Boot Recovery
```bash
sudo cp systemd/dimitri.service /etc/systemd/system/
sudo systemctl daemon-reload
sudo systemctl enable dimitri.service
sudo systemctl start dimitri.service
```

### Step 4: Health Check & System Verification
```bash
./scripts/rpi_health_check.sh
./scripts/rpi_system_report.sh
```

---

## 5. Connecting Dimitri to an External Application

To monitor any application with Dimitri:
1. **Health Endpoint**: Expose an HTTP `/health` probe returning HTTP 200 `{"status": "healthy"}`.
2. **Telemetry / Metrics**: (Optional) Expose Prometheus metrics at `/metrics`.
3. **Container Naming**: Configure your container name in `docker-compose.yml` or agent settings.
4. **Volume Mount**: Mount the application source code as read-only (`/app_source:ro`) for forensic diagnosis.
5. **Restart Whitelist**: Add the container name to `ALLOWED_SERVICES` in `recovery_helper`.

---

## 6. How to Test Failure Recovery

### Test 1: Infrastructure Failure Simulation
```bash
# Trigger synthetic crash in monitored app
curl -X POST http://127.0.0.1:8000/test/crash

# Observe Dimitri detecting failure, calling recovery helper, and restoring health in ~3-4 seconds:
docker compose logs -f agent
```

### Test 2: Application Code Error Simulation
```bash
# Trigger an unhandled KeyError
curl -X POST http://127.0.0.1:8000/test/error

# Observe traceback parsing, root cause identification, and diagnostic incident record creation:
curl http://127.0.0.1:8001/incidents
```

---

## 7. Security Model & Production Invariants

- **Docker Socket Isolation**: Prohibited on Dimitri agent container; accessible strictly by the minimal, audited `recovery-helper` container.
- **Port Bindings**: All service ports (`8000`, `8001`, `8080`, `9090`, `3000`, `9100`) strictly bound to `127.0.0.1`.
- **Non-Root Users**: Application and agent containers execute under unprivileged user accounts (`appuser`, UID `10001:10001`).
- **Secret Redaction**: `NotificationSanitizer` redacts AWS keys, private keys, authorization tokens, database URIs, and passwords from logs and alerts.
- **Rollback Safety Cap**: Automatic rollbacks are strictly capped at 1 attempt to eliminate infinite restart loops.

---

## 8. Verification & Running Tests

```bash
# Run all 141 unit and integration tests across Phases 1–13:
make test

# Run Phase 13 email notification and incident communication harness:
make test-e2e

# Inspect system status:
make status
```

---

## 9. Important Operational Notes & Disclaimers

- **Host vs. Physical Target**: Phase 11 & 12 validation verified native ARM64 container execution on Apple Silicon Mac (`Darwin arm64`) with Docker Desktop `linux/arm64` engine and Raspberry Pi OS compatibility scripts. Physical deployment to hardware target uses `systemd/dimitri.service`.
- **24-Hour Soak & Power Loss Testing**: Continuous session monitoring demonstrated zero crashes and bounded memory over test runs; physical power-pull and full 24-hour soak tests are designed to be executed during on-site hardware commissioning.
- **SMTP Alerts**: Delivered via standard SMTP with dry-run mode enabled by default (`DIMITRI_SMTP_DRY_RUN=true`).
