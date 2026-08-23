# Dimitri — Phase 9: Autonomy Policy Specification

## 1. Overview & Architecture

Dimitri implements an explicit, hierarchical autonomy gatekeeper ensuring that self-healing and code-repair actions execute strictly within configured administrative boundaries.

```
                  ┌─────────────────────────────────────┐
                  │      Trigger Operational Action     │
                  └──────────────────┬──────────────────┘
                                     │
                                     ▼
                  ┌─────────────────────────────────────┐
                  │   AutonomyPolicyEngine.evaluate()   │
                  │   Required Level vs Current Level   │
                  └──────────────────┬──────────────────┘
                                     │
                 ┌───────────────────┼───────────────────┐
                 ▼                   ▼                   ▼
      [ Action Level <= Current ] [ Level 5 Production ] [ Action Level > Current ]
                 │                   │                   │
                 ▼                   ▼                   ▼
            [ ALLOWED ]        [ FORBIDDEN ]       [ APPROVAL_REQUIRED ]
         Execute directly    "Production deploy    Halt execution & enter
                             disabled in Phase 9"  WAITING_FOR_APPROVAL
```

---

## 2. Autonomy Hierarchy

| Level | Name | Permitted Autonomous Capabilities | Prohibited Without Approval |
|---|---|---|---|
| **Level 1** | `DETECT` | Health probing, stack trace extraction, error classification, email notifications. | Container restarts, patch generation, any deployment. |
| **Level 2** | `INFRASTRUCTURE_RECOVERY` *(DEFAULT)* | Health probing, container restarts, verified recovery, notifications. | Source code changes, staging deployment, production deployment. |
| **Level 3** | `CODE_PATCH_GENERATION` | Diagnostic evidence collection, AI patch formulation, sandbox test execution. | Staging deployment, production deployment. |
| **Level 4** | `STAGING_AUTONOMY` | Patch sandbox validation, isolated staging container deployment (`:8100`), automatic rollback. | Production deployment. |
| **Level 5** | `PRODUCTION_AUTONOMY` | *Intentionally disabled in Phase 9.* | Production deployment is NOT implemented in Phase 9. |

> [!IMPORTANT]
> **Safety Invariant**: The default configuration is `DIMITRI_AUTONOMY_LEVEL=2`. At Level 2, code repair actions above Level 2 (such as staging deployments) enter `WAITING_FOR_APPROVAL` and will never execute without an explicit, cryptographically signed approval token.
>
> **Production Safety Notice**: Production deployment is NOT implemented in Phase 9.

---

## 3. Configuration & Validation

Configured via environment variable:
```bash
DIMITRI_AUTONOMY_LEVEL=2
```
Allowed values: `1`, `2`, `3`, `4`, `5`. Any invalid or malformed value safely defaults to **Level 2 (Infrastructure Recovery)** and logs a configuration error.
