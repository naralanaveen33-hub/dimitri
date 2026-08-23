# Dimitri — Self-Healing Server

Dimitri is an autonomous self-healing platform designed to monitor applications, detect infrastructure and application errors, diagnose failures, generate and validate code repairs, deploy validated repairs through controlled staging and canary workflows, and automatically roll back unsafe deployments.

Dimitri is designed for deployment on Raspberry Pi 5 / ARM64 Linux, while development can be performed on macOS, Linux, or other ARM64/x86_64 development systems where supported.

---

## What Dimitri Does

Dimitri can:

- Monitor system and application health
- Collect Prometheus metrics
- Visualize infrastructure health with Grafana
- Detect application failures
- Parse Python tracebacks
- Diagnose common Python exceptions
- Collect bounded source-code evidence
- Generate AI-assisted repair patches
- Validate patches using multiple security gates
- Run regression tests
- Build isolated Docker sandbox images
- Deploy validated patches to staging
- Monitor staging
- Automatically roll back failed staging deployments
- Require administrator approval for sensitive operations
- Deploy approved candidates through controlled production canary rollout
- Monitor production after deployment
- Automatically roll back failed production deployments
- Maintain an incident and audit history in SQLite
- Send sanitized administrator notifications

---

## Architecture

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
              Infrastructure    Application       Notifications
                 Failure           Error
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

## Phased Roadmap (Phases 1–12 Completed)

| Phase | Milestone | Status | Key Deliverables |
|---|---|---|---|
| **Phase 1** | Foundation and Environment | ✅ **Approved** | Target environment specification, directory layout, automated status script. |
| **Phase 2** | Test Application | ✅ **Approved** | FastAPI application with telemetry and controlled error injection endpoints. |
| **Phase 3** | Monitoring and Observability | ✅ **Approved** | Prometheus, Node Exporter, and Grafana dashboard provisioning on port 3000. |
| **Phase 4** | Infrastructure Recovery | ✅ **Approved** | Autonomous self-healing daemon, recovery helper, and SQLite incident ledger. |
| **Phase 5** | Application Error Diagnosis | ✅ **Approved** | Traceback parser, bounded AST context reader, error classifier, confidence score. |
| **Phase 6** | AI Code Patch Generation | ✅ **Approved** | AI provider abstraction, multi-stage patch validator, isolated Git workspaces. |
| **Phase 7** | Sandbox Validation | ✅ **Approved** | Static analysis, defect reproducer tests, integration test suite, sandbox runner. |
| **Phase 8** | Staging & Automatic Rollback | ✅ **Approved** | Immutable Docker versioning, staging deployment on port 8100, automatic rollback. |
| **Phase 9** | Autonomy Policy & Notifications | ✅ **Approved** | 5-tier autonomy hierarchy, HMAC-SHA256 approvals, sanitized notifications. |
| **Phase 10** | Production Deployment & Canary | ✅ **Approved** | 5-gate production engine, port 8101 canary, snapshot & automatic rollback. |
| **Phase 11** | Raspberry Pi 5 & Systemd | ✅ **Approved** | Native ARM64 verification, `dimitri.service` boot recovery, health scripts. |
| **Phase 12** | Operational Readiness & Soak | ✅ **Approved** | Secret scan, resource profiling, regression suite (131/131 passing). |

---

## Quick Start

### 1. Requirements
- Docker & Docker Compose (Native `linux/arm64` on Raspberry Pi 5 or Apple Silicon; `linux/amd64` on x86_64).
- Python 3.12+ (Python 3.14 compatible).

### 2. Launch Stack
```bash
# Build and start all 6 core services in the background
docker compose up -d --build

# Verify container health
docker compose ps
```

### 3. Services & Port Map
| Service | Internal Port | Host Port | Function |
|---|---|---|---|
| `dimitri-test-app` | `8000` | `127.0.0.1:8000` | Target Monitored FastAPI Application |
| `dimitri-agent` | `8001` | `127.0.0.1:8001` | Dimitri Self-Healing Agent & Metrics |
| `dimitri-recovery-helper` | `8080` | `127.0.0.1:8080` | Isolated Docker Restart Helper |
| `dimitri-prometheus` | `9090` | `127.0.0.1:9090` | Prometheus Time-Series Telemetry |
| `dimitri-grafana` | `3000` | `127.0.0.1:3000` | Real-time Observability Dashboard |
| `dimitri-node-exporter` | `9100` | `127.0.0.1:9100` | Hardware & System Metrics Exporter |

### 4. Run Test Suite
```bash
.venv/bin/python3 -m unittest discover -s tests -p "test_*.py" -v && \
.venv/bin/python3 -m unittest discover -s app/tests -p "test_*.py" -v && \
.venv/bin/python3 -m unittest discover -s agent/tests -p "test_*.py" -v
```

### 5. Automated Health Check
```bash
./scripts/rpi_health_check.sh
```

---

## License & Security
All host port mappings are strictly bound to `127.0.0.1`. Containers execute under unprivileged user accounts (`appuser`, UID `10001:10001`). Docker socket access is restricted exclusively to the minimal `recovery-helper` container.
