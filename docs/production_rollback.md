# Dimitri — Phase 10: Automatic Production Rollback

## 1. Overview & Rollback Snapshot

Before replacing any production workload, Dimitri records a `PreDeploymentSnapshot`:
- Current production container ID
- Current production image tag and immutable image digest
- Current Git commit SHA
- Active baseline health status

---

## 2. Automatic Rollback Triggers

Automatic rollback is initiated if any critical condition occurs during rollout or post-deployment monitoring:
- Production replacement startup failure
- Immediate post-replacement `/health` failure
- Unexpected container restart (> 0)
- HTTP 5xx error rate > 5%
- Process crash loop or container unavailability

---

## 3. Rollback Execution & Verification

1. Halt and remove the failed candidate production container.
2. Relaunch the exact known-good image digest recorded in `PreDeploymentSnapshot`.
3. Verify `/health` (HTTP 200) and `/metrics` (HTTP 200).
4. Mark `PRODUCTION_ROLLBACK_SUCCESS` and dispatch audit notification.
5. **Safety Invariant**: Maximum 1 automatic rollback attempt. If rollback fails $\rightarrow$ `CRITICAL_PRODUCTION_ESCALATION` and halt automation to prevent thrashing.
