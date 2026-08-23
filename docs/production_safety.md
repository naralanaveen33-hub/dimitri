# Dimitri — Phase 10: Production Safety Guardrails

## 1. Safety Invariants & Defense-in-Depth

| Guardrail | Enforcement Mechanism | Failure Outcome |
|---|---|---|
| **Production Autonomy Gate** | Requires Level 5 AND `DIMITRI_PRODUCTION_DEPLOYMENT_ENABLED=true` | `REJECTED (PRODUCTION_DEPLOYMENT_NOT_ALLOWED)` |
| **Mandatory Human Approval** | Single-use HMAC-SHA256 token tied to exact incident, commit, and image digest | `REJECTED (APPROVAL_INVALID_OR_EXPIRED)` |
| **Digest Integrity** | Verifies candidate image digest equals approved digest | `REJECTED (IMAGE_DIGEST_MISMATCH)` |
| **Staging Prerequisite** | Requires prior `STAGING_VALIDATED` verdict | `REJECTED (STAGING_NOT_VALIDATED)` |
| **Database Safety** | Prohibits automated SQL DDL / alembic migration changes | `REJECTED (DATABASE_CHANGE_REQUIRES_MANUAL_REVIEW)` |
| **Config Safety** | Prohibits changes to `.env`, secrets, Docker daemon, or SSH keys | `REJECTED (CONFIGURATION_CHANGE_REQUIRES_MANUAL_REVIEW)` |
| **Deployment Lock** | Thread-safe mutual exclusion lock on production deployments | `REJECTED (DEPLOYMENT_ALREADY_IN_PROGRESS)` |
| **Deployment Idempotency** | Duplicate requests for same incident, commit, and digest return existing record | Returns existing report without re-deploying |
| **Rollback Throttling** | Maximum 1 automatic rollback attempt | Halts automation upon rollback failure |
