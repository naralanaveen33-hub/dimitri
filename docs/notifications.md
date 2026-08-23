# Dimitri — Phase 9: Administrator Notifications & Alerting

## 1. Overview

The notification subsystem delivers structured, sanitized email alerts for all critical incident lifecycle events while preventing notification storms and secret leakage.

---

## 2. Notification Event Types & Severities

| Event Type | Severity | Description |
|---|---|---|
| `INCIDENT_DETECTED` | `WARNING` | An initial service degradation or health failure has been detected. |
| `INFRASTRUCTURE_RECOVERY_STARTED` | `INFO` | Whitelisted container restart remediation is underway. |
| `INFRASTRUCTURE_RECOVERY_SUCCEEDED` | `INFO` | Service health successfully recovered and verified. |
| `INFRASTRUCTURE_RECOVERY_FAILED` | `ERROR` | Remediation failed or max restart attempts exceeded. |
| `CODE_ERROR_DETECTED` | `WARNING` | Application exception intercepted from forensic ring buffer. |
| `CODE_DIAGNOSIS_COMPLETED` | `INFO` | Root cause diagnosed and source frame identified. |
| `PATCH_GENERATED` | `INFO` | AI patch generated on isolated repair branch. |
| `PATCH_VALIDATION_PASSED` | `INFO` | Candidate patch passed all sandbox and defect reproducer tests. |
| `PATCH_VALIDATION_FAILED` | `WARNING` | Candidate patch failed AST validation or sandbox test. |
| `STAGING_DEPLOYED` | `INFO` | Candidate container launched on staging port `8100`. |
| `STAGING_VALIDATED` | `INFO` | Staging container passed health and stability checks. |
| `STAGING_FAILED` | `ERROR` | Candidate failed in staging; rollback initiated. |
| `STAGING_ROLLBACK_STARTED` | `WARNING` | Staging container halted; restoring known-good image. |
| `STAGING_ROLLBACK_SUCCEEDED` | `INFO` | Known-good image successfully restored on staging. |
| `STAGING_ROLLBACK_FAILED` | `CRITICAL` | Rollback restoration failed; manual intervention required. |
| `APPROVAL_REQUIRED` | `WARNING` | Action requires human authorization at current autonomy level. |
| `APPROVAL_GRANTED` | `INFO` | Administrator approved pending action with token. |
| `APPROVAL_REJECTED` | `WARNING` | Administrator rejected pending action. |
| `CRITICAL_ESCALATION` | `CRITICAL` | Max recovery attempts exhausted or unrecoverable error. |

---

## 3. Secret & Credential Sanitization

All alert bodies and stack traces pass through `NotificationSanitizer` before transmission:
- Passwords (`password=...`) $\rightarrow$ `[REDACTED_PASSWORD]`
- AWS Access Keys (`AKIA...`) $\rightarrow$ `[REDACTED_AWS_KEY]`
- Private Keys (`BEGIN RSA PRIVATE KEY`) $\rightarrow$ `[REDACTED_PRIVATE_KEY]`
- Bearer Tokens (`Bearer ...`) $\rightarrow$ `Bearer [REDACTED_BEARER_TOKEN]`
- Database URLs (`postgres://user:pass@...`) $\rightarrow$ Redacted password

---

## 4. SMTP Configuration & Dry-Run Mode

```env
NOTIFICATION_DRY_RUN=true
SMTP_HOST=localhost
SMTP_PORT=587
SMTP_USERNAME=
SMTP_PASSWORD=
SMTP_FROM=dimitri-alerts@localhost
ADMIN_EMAIL=admin@localhost
```

When `NOTIFICATION_DRY_RUN=true`, emails are formatted and logged without establishing external network connections, preventing failures during local or offline testing.
