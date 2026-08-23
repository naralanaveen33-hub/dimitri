# Dimitri — Self-Healing Server

> **Current Status:** Phase 4 (Incident Detection + Safe Infrastructure Recovery) Completed  
> **Target Platform:** Raspberry Pi 5 (Debian 12 Bookworm / Raspberry Pi OS 64-bit `aarch64`) & POSIX Compatible

---

## 1. What Dimitri Is

**Dimitri** is an automated, resilient, self-healing server infrastructure engine engineered primarily for edge and single-board computers like the **Raspberry Pi 5**. Dimitri is designed to provide autonomous operational continuity: monitoring system and containerized workload health, identifying anomalies, diagnosing root causes, and executing verified remediation steps with comprehensive audit trails.

---

## 2. Long-Term Goal

The long-term vision of Dimitri encompasses both:
1. **Infrastructure Self-Healing:** Autonomous mitigation of service outages, container crashes, resource exhaustion, and network stalls.
2. **Autonomous Code Repair:** Safe, isolated AI-driven code repair for application errors (extracting stack traces, formulating minimal patches, validating in ephemeral Git branches and Docker sandboxes, verified deployment, and instant regression rollback).

---

## 3. Current Status: Phase 4 (Incident Detection + Safe Infrastructure Recovery)

This repository is currently at the completion of **Phase 4**.

- **Phase 1 (Foundation and Environment):** Completed & Approved.
- **Phase 2 (Test Application):** Completed & Approved.
- **Phase 3 (Monitoring and Observability):** Completed & Approved.
- **Phase 4 (Incident Detection + Safe Infrastructure Recovery):** Autonomous self-healing engine (`agent/`) detecting failures, managing incidents, enforcing strict security policies, executing safe container restarts without mounting the Docker socket into the agent, verifying post-recovery stability, persisting SQLite audit ledgers, and exposing Prometheus self-healing metrics.

---

## 4. Architecture

```
Raspberry Pi 5 / Host Runtime
       │
       ├── Node Exporter (:9100) ──────┐
       │   (CPU, RAM, Disk, Net)       │
       │                               ▼
       ├── Dimitri Test App (:8000) ───► Prometheus (:9090) ──► Grafana (:3000)
       │   (/metrics, /health)         ▲                       ("Dimitri — System Health")
       │                               │
       ├── Dimitri Agent (:8001) ──────┘
       │   (Detection → Incident → Diagnosis → Policy → Remediation → Verifier)
       │   │
       │   ▼ (HTTP POST /restart)
       └── Recovery Helper (:8080) ──► Docker Daemon (Restarts Test App)
```

---

## 5. Phase 4 Capabilities & Subsystems

### A. Autonomous Detection & Diagnosis
- Polls target health every 5.0s via dual HTTP `/health` probes and Prometheus metric `dimitri_app_health_status`.
- Deterministic diagnosis classifies root causes (`APPLICATION_HEALTHCHECK_FAILED_503`, `APPLICATION_PROCESS_UNREACHABLE`).

### B. Strict Policy Engine & Action Whitelist
- Permitted actions: `restart_container`, `retry_health_check`.
- Permitted services: `test-app`.
- Disallows and blocks any arbitrary shell commands, container names, or system tampering tokens.

### C. Isolated Recovery Helper (Docker Socket Security)
- Dimitri Agent container **never mounts `/var/run/docker.sock`** and runs as unprivileged user `appuser` (UID 10001).
- Communication is routed via HTTP to the isolated `dimitri-recovery-helper` microservice which validates requests against an immutable whitelist before executing container restarts.

### D. Multi-Step Verification & Stability Window
- Post-recovery health is probed and monitored over a configurable stability window (default: 10s) before transitioning an incident to `RESOLVED`.
- Max retry limit (3 attempts) with exponential/linear cooldown. Fails gracefully to `ESCALATED` to prevent infinite restart loops.

### E. SQLite Incident Ledger
- Persists full lifecycle timelines and structured JSON audit trails to `/app/data/incidents.db`.

### F. Prometheus Self-Healing Metrics
- `dimitri_incidents_total`: Total detected incidents.
- `dimitri_incidents_active`: Currently active incidents.
- `dimitri_recovery_attempts_total`: Total remediation attempts.
- `dimitri_recoveries_successful_total`: Total successful self-heals.
- `dimitri_recoveries_failed_total`: Total escalations / failed recoveries.
- `dimitri_incident_resolution_seconds`: Histogram of resolution time.

---

## 6. What is Intentionally NOT Implemented Yet

To maintain strict phased governance:
- ❌ **No automatic source code modification or live file patching.**
- ❌ **No live AI / LLM API calls.**
- ❌ **No automated Git branch patch generation.**
- ❌ **No Alertmanager or email/SMTP dispatching.**
- ❌ **No external PostgreSQL cluster.**

---

## 7. Port Reference & Local Access

All ports are strictly bound to loopback `127.0.0.1` for security:

| Service | Port | Endpoint URL | Description |
| :--- | :--- | :--- | :--- |
| **Grafana** | `3000` | `http://127.0.0.1:3000` | Operational & Self-Healing Dashboards |
| **Prometheus** | `9090` | `http://127.0.0.1:9090` | Telemetry Storage & Target Scrapers |
| **Dimitri Agent** | `8001` | `http://127.0.0.1:8001/metrics` | Self-Healing Daemon & Metrics |
| **Recovery Helper**| `8080` | `http://127.0.0.1:8080/` | Internal Isolated Recovery Interface |
| **Node Exporter** | `9100` | `http://127.0.0.1:9100/metrics` | Host System Metrics |
| **Dimitri Test App**| `8000` | `http://127.0.0.1:8000/` | Workload & Failure Simulation Probe |

---

## 8. Running the Complete Stack

### Start Stack
```bash
# Build and launch all services in background
docker compose up -d --build

# Inspect container status and healthchecks
docker compose ps
```

### Stop Stack
```bash
docker compose down
```

---

## 9. End-to-End Self-Healing Failure Test

To verify autonomous detection, diagnosis, remediation, and resolution:

1. **Verify Baseline Health:**
   ```bash
   curl -s http://127.0.0.1:8000/health
   # Expected: {"status":"healthy",...}
   ```

2. **Trigger Simulated Failure:**
   ```bash
   curl -s -X POST http://127.0.0.1:8000/test/failure \
     -H "Content-Type: application/json" \
     -d '{"mode": "unhealthy", "reason": "Simulated memory saturation"}'
   ```

3. **Observe Autonomous Self-Healing:**
   ```bash
   # Tail agent logs to observe detection, restart, and stability verification
   docker logs -f dimitri-agent
   ```

4. **Verify Resolution:**
   ```bash
   # Application restored and sustained healthy
   curl -s http://127.0.0.1:8000/health
   
   # Check Agent Metrics
   curl -s http://127.0.0.1:8001/metrics | grep dimitri_recoveries_successful_total
   ```
