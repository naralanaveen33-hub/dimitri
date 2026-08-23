# Dimitri — Phase 11: Security Audit & Raspberry Pi Hardening

## 1. Security Invariants & Isolation Checklist

| Security Control | Implementation Mechanism | Status |
|---|---|---|
| **Agent Non-Root Execution** | Runs under unprivileged user (`appuser`, UID 10001) | **VERIFIED** |
| **Application Non-Root Execution** | Runs under unprivileged user (`appuser`, UID 10001) | **VERIFIED** |
| **No Docker Socket in Agent** | Agent cannot access `/var/run/docker.sock` | **VERIFIED** |
| **Recovery Helper Isolation** | Single endpoint `/services/test-app/restart` with whitelist validation | **VERIFIED** |
| **Localhost Binding** | All host port bindings strictly bound to `127.0.0.1` | **VERIFIED** |
| **Source Mount Protection** | Source code mounted strictly read-only (`:ro`) into Agent | **VERIFIED** |
| **Secret Sanitization** | Regex and key masks prevent `.env` / tokens in logs and DB | **VERIFIED** |
| **Cryptographic Approvals** | HMAC-SHA256 tokens required for actions above current autonomy | **VERIFIED** |
| **Production Safety Gates** | Autonomy Level 5 + Feature Flag + Snapshot + Canary | **VERIFIED** |
| **Database DDL Blocking** | Automated SQL DDL migration changes blocked from auto-deployment | **VERIFIED** |

---

## 2. Raspberry Pi Host Hardening Recommendations

1. **Firewall (`ufw`)**: Enable UFW to block external access to container ports (ports 3000, 8000, 8001, 8080, 9090, 9100 are loopback-bound).
2. **SSH Protection**: Use SSH keys only (`PasswordAuthentication no`), disable root login.
3. **File Permissions**: Ensure `/opt/dimitri/.env` has permissions `0600`.
