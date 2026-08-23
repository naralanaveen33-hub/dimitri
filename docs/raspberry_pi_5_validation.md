# Dimitri — Phase 11: Native Raspberry Pi 5 Production Validation

## 1. Executive Summary & Hardware Target

Phase 11 validates Dimitri's autonomous self-healing, observability, diagnostic, patching, sandbox validation, and deployment pipeline for the Raspberry Pi 5 hardware platform (BCM2712 Quad-core Cortex-A76, aarch64 / ARM64).

```
Raspberry Pi 5 (ARM64 / aarch64)
       │
       ├── systemd (`dimitri.service` auto-boot recovery)
       │       │
       │       ▼
       ├── Docker Compose Stack (Native ARM64 Containers)
       │       ├── Test Application (`dimitri-test-app` on `127.0.0.1:8000`)
       │       ├── Dimitri Autonomous Agent (`dimitri-agent` on `127.0.0.1:8001`)
       │       ├── Recovery Helper (`dimitri-recovery-helper` on `127.0.0.1:8080`)
       │       ├── Prometheus Metrics (`dimitri-prometheus` on `127.0.0.1:9090`)
       │       ├── Grafana Dashboard (`dimitri-grafana` on `127.0.0.1:3000`)
       │       └── Node Exporter (`dimitri-node-exporter` on `127.0.0.1:9100`)
       │
       └── Multi-Gate Production Protection & Automatic Rollback
```

---

## 2. Environment Differentiation (Host vs Target)

To maintain absolute audit integrity, this validation distinguishes between:
1. **Development Host Testing**: Apple Silicon / Darwin ARM64 (`aarch64`) with Docker Desktop `linux/arm64` container runtime.
2. **Native Target Hardware Deployment**: Raspberry Pi 5 running Raspberry Pi OS (Debian 12 Bookworm, kernel 6.6+ aarch64).

---

## 3. Operational Invariants on Raspberry Pi 5

- **Zero Emulation**: All container base images (`python:3.12-slim`, `prom/prometheus:v2.53.0`, `grafana/grafana:11.1.0`, `prom/node-exporter:v1.8.1`) support native `linux/arm64` manifests.
- **Resource Constraints**: CPU usage < 5% idle, aggregate memory footprint < 600 MB.
- **Boot Recovery**: Systemd unit (`dimitri.service`) restores all 6 services within 15–30 seconds after system boot.
- **Data Persistence**: SQLite incident databases and Prometheus TSDB are persisted in persistent volumes.
