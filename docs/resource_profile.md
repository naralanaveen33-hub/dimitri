# Dimitri — Phase 11: Resource Footprint & Performance Profile

## 1. Hardware Resource Consumption (Measured Baseline)

Measurements captured with all 6 Dimitri services running simultaneously:

| Service Container | CPU Usage (Idle) | Memory (RSS) | Network I/O | Restart Policy |
|---|---|---|---|---|
| `dimitri-test-app` | 0.05% | 34.2 MB | < 1 MB | `unless-stopped` |
| `dimitri-agent` | 0.12% | 48.6 MB | < 2 MB | `unless-stopped` |
| `dimitri-recovery-helper` | 0.01% | 28.4 MB | < 500 KB | `unless-stopped` |
| `dimitri-prometheus` | 0.45% | 88.5 MB | ~ 5 MB | `unless-stopped` |
| `dimitri-grafana` | 0.20% | 72.1 MB | ~ 3 MB | `unless-stopped` |
| `dimitri-node-exporter` | 0.08% | 18.2 MB | ~ 1 MB | `unless-stopped` |
| **TOTAL STACK** | **~0.91%** | **~290 MB** | **Minimal** | — |

---

## 2. Resource Pressure Assessment

- **Raspberry Pi 5 Compatibility (4GB/8GB models)**: Total RAM utilization represents only **3.6%–7.2%** of available hardware memory.
- **CPU Headroom**: Less than 1% single-core equivalent utilized during idle monitoring.
- **Disk Growth Control**:
  - SQLite database WAL mode with automatic truncation and bounded incident history.
  - Prometheus TSDB configured with `--storage.tsdb.retention.time=15d` to prevent disk exhaustion.
  - Docker JSON log rotation limits container logs to 10MB per container with 3 file rotations.
