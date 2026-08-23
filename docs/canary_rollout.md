# Dimitri — Phase 10: Canary Rollout & Validation

## 1. Overview & Isolation Architecture

Before replacing live production workloads, candidate images are launched in an isolated canary container (`dimitri-production-canary`) on loopback port `8101`.

```
Production Environment (Host)
       │
       ├── Live Production Container (`dimitri-test-app` on `127.0.0.1:8000`)
       │
       └── Isolated Canary Container (`dimitri-production-canary` on `127.0.0.1:8101`)
                │
                ├── Immutable Candidate Digest
                ├── Non-root Execution (`10001:10001`)
                ├── Resource Quotas (`--cpus 1.0`, `--memory 512m`, `--pids-limit 100`)
                └── Health Probe & Observation Window
```

---

## 2. Canary Evaluation Criteria

The canary container must satisfy:
1. **Initial Health Probe**: `/health` returns HTTP 200 with `{"status": "healthy"}` within 10 seconds of startup.
2. **Initial Metrics Probe**: `/metrics` returns HTTP 200 within 10 seconds.
3. **Observation Window**: Configurable duration (default 60s, configurable for testing).
4. **Failure Thresholds**:
   - Any healthcheck failure
   - Container restart count > 0
   - HTTP 5xx error rate > 5%
   - Latency threshold violation
   - Process crash

If any failure occurs $\rightarrow$ `CANARY_FAILED`: the canary container is destroyed, live production container remains untouched, and an alert is dispatched.
