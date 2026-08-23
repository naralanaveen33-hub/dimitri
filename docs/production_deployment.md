# Dimitri — Phase 10: Controlled Production Deployment

## 1. Overview & Architecture

Production deployment is the final and most critical operational layer of the Dimitri autonomous self-healing server. It promotes a repaired and validated application candidate into live production service behind multiple independent safety gates.

```
                  ┌─────────────────────────────────────────┐
                  │    Production Deployment Requested      │
                  └────────────────────┬────────────────────┘
                                       │
                                       ▼
                  ┌─────────────────────────────────────────┐
                  │  Gate 1: Autonomy Level 5 & Flag Check  │
                  └────────────────────┬────────────────────┘
                                       │
                                       ▼
                  ┌─────────────────────────────────────────┐
                  │  Gate 2: Staging Validation Check       │
                  └────────────────────┬────────────────────┘
                                       │
                                       ▼
                  ┌─────────────────────────────────────────┐
                  │  Gate 3: DB & Config Safety Guard       │
                  └────────────────────┬────────────────────┘
                                       │
                                       ▼
                  ┌─────────────────────────────────────────┐
                  │  Gate 4: Mandatory Approval & Digest    │
                  └────────────────────┬────────────────────┘
                                       │
                                       ▼
                  ┌─────────────────────────────────────────┐
                  │  Gate 5: Mutual Exclusion Lock          │
                  └────────────────────┬────────────────────┘
                                       │
                                       ▼
                  ┌─────────────────────────────────────────┐
                  │  Stage 1: Pre-Deployment Snapshot       │
                  └────────────────────┬────────────────────┘
                                       │
                                       ▼
                  ┌─────────────────────────────────────────┐
                  │  Stage 2: Canary Deployment & Probes    │
                  └────────────────────┬────────────────────┘
                                       │
                                       ▼
                  ┌─────────────────────────────────────────┐
                  │  Stage 3: Production Container Rollout  │
                  └────────────────────┬────────────────────┘
                                       │
                                       ▼
                  ┌─────────────────────────────────────────┐
                  │  Stage 4: Post-Deployment Monitoring    │
                  └────────────────────┬────────────────────┘
                                       │
                                       ▼
                  ┌─────────────────────────────────────────┐
                  │  Stage 5: PRODUCTION_VALIDATED          │
                  └─────────────────────────────────────────┘
```

---

## 2. Production Autonomy Policy

Production deployment requires **both**:
```env
DIMITRI_AUTONOMY_LEVEL=5
DIMITRI_PRODUCTION_DEPLOYMENT_ENABLED=true
```

If either setting is absent or false:
- Return `PRODUCTION_DEPLOYMENT_NOT_ALLOWED` or `AUTONOMY_LEVEL_BELOW_PRODUCTION`.
- Default: `DIMITRI_AUTONOMY_LEVEL=2` and `DIMITRI_PRODUCTION_DEPLOYMENT_ENABLED=false` (Production deployment is disabled by default).

---

## 3. Mandatory Approval Gate & Digest Binding

Every production deployment requires an explicit, single-use, HMAC-SHA256 authenticated administrator approval bound to:
1. Exact `incident_id`
2. Exact repair Git commit SHA
3. Exact immutable Docker image digest (e.g. `dimitri-app:repair-<incident-id>-<commit_sha>`)
4. Time-limited expiration TTL (default 3600 seconds)

An approval signed for one image digest **never** authorizes another image digest.
