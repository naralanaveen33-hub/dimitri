# Dimitri — Phase 9: Human-in-the-Loop Approval Model

## 1. Overview & Security Guarantees

When Dimitri is configured at an autonomy level below an action's requirement (e.g. Level 2 with Staging Deployment requiring Level 4), the action enters `WAITING_FOR_APPROVAL`.

### Non-Negotiable Safety Rules:
1. **Single-Use, Cryptographic Tokens**: Each approval request generates an HMAC-SHA256 token tied specifically to that approval request.
2. **Explicit & Auditable**: Approvals cannot be reused, shared between incidents, or applied to different actions.
3. **Time-Limited**: Requests expire after a configurable TTL (default 1 hour = 3600 seconds). Expired requests are permanently rejected.
4. **Zero Unauthenticated Endpoints**: There are NO unauthenticated approval HTTP endpoints.

---

## 2. Approval Record Schema

```json
{
  "approval_id": "APP-1787502881-6DFE7487",
  "incident_id": "INC-2026-000002",
  "requested_action": "DEPLOY_STAGING",
  "required_level": 4,
  "current_level": 2,
  "status": "PENDING",
  "approver": null,
  "decision_reason": null,
  "approval_token": "54c00605a9fb...",
  "created_at": 1787502881.0,
  "expires_at": 1787506481.0
}
```

---

## 3. Local CLI Approval Command

Administrators authorize pending actions using the local Dimitri approval command:

```bash
# Grant approval
.venv/bin/python3 -c "
from approvals.approval_manager import ApprovalManager
from storage import SQLiteIncidentStorage

storage = SQLiteIncidentStorage('./data/incidents.db')
mgr = ApprovalManager()
mgr.grant_approval(
    approval_id='APP-1787502881-6DFE7487',
    approval_token='54c00605a9fb...',
    approver='admin@internal',
    decision_reason='Staging verified by architect'
)
"
```
