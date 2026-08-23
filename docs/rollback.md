# Dimitri — Phase 8: Automatic Rollback Engine

## 1. Overview & Mechanics

The **Automatic Rollback Engine** in Dimitri guarantees self-healing recovery if a candidate patch deployed to the staging environment fails health probes, regression verification, or stability monitoring.

```
       Candidate Deployment Failure Detected (Staging)
                            │
                            ▼
              [ Stop Candidate Container ]
              docker rm -f dimitri-staging-app
                            │
                            ▼
              [ Lookup Known-Good Image ]
              Read data/known_good_registry.json
                            │
                            ▼
              [ Deploy Known-Good Image ]
              Start dimitri-staging-app with known-good tag
                            │
                            ▼
              [ Verify Recovery Health ]
              Probe /health and /metrics (HTTP 200 OK)
                            │
              ┌─────────────┴─────────────┐
              ▼                           ▼
      [ Health Verified ]         [ Health Failed ]
              │                           │
              ▼                           ▼
     [ ROLLBACK_SUCCESS ]       [ CRITICAL_ESCALATION ]
   Audit record saved         Audit record saved
```

---

## 2. Safety Invariants & Boundary Constraints

The rollback mechanism adheres to strict non-negotiable safety rules:
1. **Never Touch Production**: Rollbacks affect only the staging environment (`dimitri-staging-app`). Production containers and traffic remain 100% untouched.
2. **Never Modify Main Branch**: Git history and `main` branch are never modified or force-pushed.
3. **Preserve Repair Branches**: Repair branches (`fix/incident-INC-*`) are preserved for developer and architect forensics.
4. **Finite Retry Bound**: If a rollback attempt to the known-good image fails health verification, Dimitri halts immediately and raises `CRITICAL_ESCALATION` rather than entering an infinite restart loop.

---

## 3. Rollback State Transitions

| Transition | Action Taken |
|---|---|
| `STAGING_FAILED` $\rightarrow$ `ROLLING_BACK` | Candidate container halted; known-good image deployment initiated. |
| `ROLLING_BACK` $\rightarrow$ `ROLLBACK_VERIFYING` | Restored container health and metrics probed across verification window. |
| `ROLLBACK_VERIFYING` $\rightarrow$ `ROLLBACK_SUCCESS` | Restored image verified healthy; audit report generated. |
| `ROLLBACK_VERIFYING` $\rightarrow$ `CRITICAL_ESCALATION` | Restored image failed health checks; manual intervention required. |

---

## 4. Telemetry & Observability

Prometheus metrics exposed on `:8001`:
- `dimitri_staging_rollbacks_total`: Total rollback attempts.
- `dimitri_staging_rollbacks_successful_total`: Total verified successful rollbacks.
- `dimitri_staging_rollbacks_failed_total`: Total critical rollback failures.
