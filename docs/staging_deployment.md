# Dimitri — Phase 8: Controlled Staging Deployment

## 1. Overview & Architecture

Phase 8 implements the **Controlled Staging Deployment Subsystem** in Dimitri. Once an AI-generated code patch passes all Phase 7 sandbox tests (`PATCH_ACCEPTED`), Dimitri builds an immutable versioned Docker image, registers the current known-good baseline, and provisions the candidate into a dedicated, isolated staging environment (`dimitri-staging-app` on port `8100`).

```
              ┌─────────────────────────────────────────┐
              │   PATCH_ACCEPTED Candidate (Phase 7)    │
              └────────────────────┬────────────────────┘
                                   │
                                   ▼
              ┌─────────────────────────────────────────┐
              │      Record Known-Good Staging Image    │
              └────────────────────┬────────────────────┘
                                   │
                                   ▼
              ┌─────────────────────────────────────────┐
              │  Build Immutable Image:                 │
              │  dimitri-app:repair-<incident>-<commit> │
              └────────────────────┬────────────────────┘
                                   │
                                   ▼
              ┌─────────────────────────────────────────┐
              │  Deploy to Isolated Staging Container   │
              │  dimitri-staging-app (127.0.0.1:8100)   │
              │  CPU: 1.0, RAM: 512MB, PIDs: 100        │
              └────────────────────┬────────────────────┘
                                   │
                                   ▼
              ┌─────────────────────────────────────────┐
              │      Staging Health & Metrics Probes    │
              │      Regression Defect Reproducers      │
              │      Stability Observation Window       │
              └────────────────────┬────────────────────┘
                                   │
                 ┌─────────────────┴─────────────────┐
                 ▼                                   ▼
       [ All Stages Pass ]                 [ Any Stage Fails ]
                 │                                   │
                 ▼                                   ▼
       [ STAGING_VALIDATED ]               [ Trigger Rollback ]
   Promote to Known-Good Image             Restore Known-Good Image
```

---

## 2. Strict Safety Boundaries & Isolation Controls

1. **Zero Production Mutation**: The production container (`dimitri-test-app` on `127.0.0.1:8000`), production network, production volumes, and `main` branch are completely isolated and never modified by staging deployments.
2. **Loopback-Only Binding**: Staging binds exclusively to `127.0.0.1:8100`.
3. **Immutable Tagging**: Images must follow strict allowlist formats (e.g. `dimitri-app:repair-<incident_id>-<commit_sha>`). Tagging as `latest` is prohibited.
4. **Non-Root Execution**: Runs as unprivileged `appuser:appgroup` (`UID 10001:10001`).
5. **No Docker Socket**: The agent container has no Docker socket mounted.

---

## 3. Staging Deployment Lifecycle & States

| State | Description |
|---|---|
| `STAGING_DEPLOYMENT_REQUESTED` | Staging deployment cycle initiated for accepted patch. |
| `BUILDING` | Immutable Docker image build in progress. |
| `BUILT` | Candidate image built and inspected. |
| `STAGING_DEPLOYING` | Starting `dimitri-staging-app` on port 8100 with resource limits. |
| `STAGING_HEALTH_CHECK` | Probing `/health` (HTTP 200) and `/metrics` (HTTP 200). |
| `STAGING_TESTING` | Running unit tests and defect reproducer against staging. |
| `STAGING_MONITORING` | Observing stability (crashes, restart counts, HTTP 5xx error rate). |
| `STAGING_VALIDATED` | Deployment succeeded; candidate promoted to known-good image. |
| `STAGING_FAILED` | Deployment or test failed; initiates automatic rollback. |

---

## 4. Monitoring Thresholds

- **HTTP 5xx Error Rate**: Threshold $> 5\%$ triggers immediate failure.
- **Container Restarts**: Threshold $> 0$ restarts during stability window triggers failure.
- **Healthcheck Probe**: Any non-200 or `"status": "unhealthy"` triggers failure.
- **Regression Reproducer**: Any unhandled exception triggers failure.
