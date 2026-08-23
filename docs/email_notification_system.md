# Dimitri — Email Notification & Incident Communication System

## 1. Overview & Core Philosophy

Dimitri's incident communication system delivers a **single, dual-level, responsive email** that answers the complete incident lifecycle. It is structured so that a non-technical administrator can understand the incident within the first few seconds without reading any technical details, while providing comprehensive forensic data and diffs further down for engineers.

---

## 2. Seven Core Questions (Strict Sequential Order)

Every incident email answers these 7 core questions at the very top in simple language:
1. **WHAT HAPPENED?**
2. **WHY DID IT HAPPEN?**
3. **WHAT WAS AFFECTED?**
4. **WHAT CHANGED?**
5. **WHAT DID DIMITRI DO?**
6. **WHAT IS THE CURRENT STATE?**
7. **DO I NEED TO DO ANYTHING?**

Raw stack traces, Docker IDs, Git SHAs, Prometheus queries, and SQL internals are strictly excluded from the Human Summary section and isolated in the Technical Details section below.

---

## 3. Status Badges & Visual Indicator Mapping

| Status Badge Text | Color Category | Use Case |
|---|---|---|
| `[ RECOVERED ]` / `[ RESOLVED ]` | **GREEN** | Infrastructure recovery succeeded, health restored (HTTP 200). |
| `[ DEPLOYMENT SUCCESSFUL ]` | **GREEN** | Repaired release passed canary validation and deployed to production. |
| `[ ROLLBACK SUCCESSFUL ]` | **GREEN** | Failed candidate automatically reverted to known-good revision. |
| `[ CODE ERROR DETECTED ]` | **YELLOW** | Application exception diagnosed; root cause identified. |
| `[ STAGING VALIDATED ]` | **YELLOW** | Repaired release passed staging tests on port 8100. |
| `[ ACTION REQUIRED ]` | **ORANGE** | Autonomy Level 5 approval required prior to production rollout. |
| `[ ERROR ]` / `[ CANARY FAILED ]`| **RED** | Sandbox test or canary validation failed. |
| `[ CRITICAL ]` | **CRITICAL** | Production escalation; automatic rollback safety limit reached. |

---

## 4. Change Summary Matrix

Every incident email explicitly itemizes the change boundary:
- **Before State**: Initial degraded state (e.g. `Application Unhealthy (HTTP 503)` or `KeyError in Legacy Release`).
- **Change Applied**: Explicit action taken (e.g. `Container Restarted` or `Promoted dimitri-app:repair-12345`).
- **After State**: Resulting operational state (e.g. `Application Healthy (HTTP 200)`).
- **Production Note**: Clear distinction between `PROPOSED`, `STAGING ONLY`, or `PRODUCTION APPLIED`.

---

## 5. Technical Details & Forensic Section

Below the human summary, the email includes:
- Incident ID, Service Name, Environment, Severity, and Detection Method.
- Exception Type, Message, HTTP Method, Endpoint, and Status Code.
- Source File, Line Number, and Function.
- **Observed Facts vs Dimitri Inference** (clearly separated).
- Container Name, Container ID, Docker Image, and Image Digest.
- Git Branch, Git Commit, Patch ID, Approval ID, and Deployment/Rollback IDs.
- Code Repair Unified Diff (with Before and After snippets).
- Sanitized Stack Trace (with zero leaked credentials or passwords).
