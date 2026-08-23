# Dimitri — Incident Lifecycle & State Machine

## Incident State Machine

```
   [Service Failure Detected]
               │
               ▼
         ┌───────────┐
         │ DETECTED  │ ◄─── (Incident Created, ID: INC-YYYY-NNNNNN)
         └─────┬─────┘
               │
               ▼
        ┌─────────────┐
        │ DIAGNOSING  │ ◄─── (Determine Root Cause & Select Action)
        └──────┬──────┘
               │
        [Policy Check] ─── (Rejected) ──► ┌───────────┐
               │                          │ ESCALATED │
          (Approved)                      └───────────┘
               │                                ▲
               ▼                                │ (Attempts >= 3)
        ┌─────────────┐                         │
   ┌──► │ RECOVERING  │ ────────────────────────┘
   │    └──────┬──────┘
   │           │ (Recovery Action Dispatched)
   │           ▼
   │    ┌─────────────┐
   └─── │  VERIFYING  │ ◄─── (Stability Window: 10s Sustained Health)
(Relapse)└─────┬──────┘
               │ (Sustained Health Confirmed)
               ▼
         ┌───────────┐
         │ RESOLVED  │
         └───────────┘
```

---

## State Definitions

| State | Description | Trigger / Transition |
| :--- | :--- | :--- |
| `DETECTED` | Workload degradation detected via HTTP probe or Prometheus. | Incident instantiated in SQLite; `dimitri_incidents_active` set to 1. |
| `DIAGNOSING` | Classifying failure pattern and determining remediation playbook. | Root cause classified; recommended action selected. |
| `RECOVERING` | Approved recovery action dispatched to Recovery Helper. | Cooldown enforced; attempt counter incremented. |
| `VERIFYING` | Monitoring workload recovery and sustained health. | Probes `/health` over stability period (e.g. 10s). |
| `RESOLVED` | Health confirmed throughout stability window. | Incident marked resolved; `dimitri_recoveries_successful_total` incremented. |
| `FAILED` | Intermediate attempt failed during recovery or verification. | Stays active for retry if `recovery_attempts < max_attempts`. |
| `ESCALATED` | Maximum retry limit (3) exceeded or policy rejection. | Self-healing halts to prevent thrashing; human intervention requested. |
