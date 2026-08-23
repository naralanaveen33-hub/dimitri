# Dimitri — Architecture Specification

## 1. Overview
Dimitri is an autonomous self-healing server operations engine designed for single-board computers (Raspberry Pi 5) and containerized edge workloads. Dimitri continuously observes service health, detects failures, creates immutable incident records, applies strict policy validation, executes safe remediation, verifies post-recovery stability, and visualizes system state.

```
┌─────────────────────────────────────────────────────────────┐
│                    Dimitri Management Plane                 │
│      (SQLite Incident Ledger, Policy Engine, REST API)      │
└──────────────────────────────┬──────────────────────────────┘
                               │
┌──────────────────────────────▼──────────────────────────────┐
│                  Dimitri Self-Healing Agent                 │
│  - Health Monitor (Dual HTTP probe + Prometheus polling)    │
│  - Incident State Machine (Lifecycle: DETECTED → RESOLVED)  │
│  - Policy Gatekeeper (Strict action & service whitelist)    │
│  - Remediation Client (Rate limits, max attempts, cooldown) │
│  - Multi-Phase Recovery Verifier (Stability window probe)   │
└──────────────┬──────────────────────────────┬───────────────┘
               │                              │
               ▼ (HTTP /restart)              ▼ (Scrapes)
┌──────────────────────────────┐ ┌─────────────────────────────┐
│       Recovery Helper        │ │    Prometheus & Grafana     │
│   (Isolated Docker Socket)   │ │  (Metrics & System Health)  │
└──────────────┬───────────────┘ └─────────────▲───────────────┘
               │ (docker restart)              │
               ▼                               │
┌──────────────────────────────────────────────┴───────────────┐
│                    Monitored Workload Layer                  │
│       - Dimitri Test Application (FastAPI Container)         │
│       - Node Exporter (Host System & Hardware Metrics)       │
└─────────────────────────────────────────────────────────────┘
```

---

## 2. Core Subsystems

### A. Health Monitor (`agent/monitor.py`)
- Executes periodic polling cycles (default: every 5.0s).
- Evaluates dual signals: direct HTTP `/health` probes and Prometheus metric `dimitri_app_health_status`.
- Dispatches structured `HealthCheckResult` upon detection of service anomalies.

### B. Incident Manager (`agent/incident.py`)
- Coordinates the deterministic incident lifecycle.
- Ensures only one active incident exists per service at a time to prevent thrashing.
- Manages state transitions and records immutable `AuditEvent` entries.

### C. Policy Engine (`agent/policy.py`)
- Whitelist-only security gatekeeper.
- Permitted actions: `restart_container`, `retry_health_check`.
- Permitted services: `test-app`.
- Blocks any command injection tokens (`rm`, `reboot`, `sudo`, `exec`, `sh`).

### D. Recovery Helper (`agent/recovery_helper/`)
- Isolates Docker daemon privileges away from the Dimitri Agent.
- Exposes only `POST /services/{service}/restart` with strict target validation.

### E. Recovery Verifier (`agent/verifier.py`)
- Performs immediate health checks followed by a sustained stability window (default: 10s).
- Validates that the application does not relapse before marking the incident `RESOLVED`.

### F. Persistence Layer (`agent/storage.py`)
- SQLite storage backend (`incidents` and `incident_audit_events` tables).
- Replaceable protocol allowing seamless future migration to PostgreSQL.
