# Dimitri — Security Model & Privilege Isolation

## 1. Principles
Dimitri is designed under strict **Least Privilege** and **Zero Trust** security principles. Autonomous systems must never possess unchecked shell execution, arbitrary filesystem write capabilities, or unfettered root daemon access.

---

## 2. Docker Socket Security Boundary

### Problem Statement
Mounting `/var/run/docker.sock` directly into an autonomous agent container is a major security risk: any vulnerability in the agent could allow an attacker or buggy routine to escape container isolation, spawn privileged containers, or manipulate the host.

### Dimitri's Solution: Isolated Recovery Helper
```
┌─────────────────────────────────────────────────────────────┐
│                      Dimitri Agent                          │
│  - Runs as unprivileged user 'appuser' (UID 10001)          │
│  - NO /var/run/docker.sock mounted                          │
│  - Communicates ONLY over internal HTTP network             │
└──────────────────────────────┬──────────────────────────────┘
                               │
            HTTP POST /services/test-app/restart
                               │
┌──────────────────────────────▼──────────────────────────────┐
│                  Dimitri Recovery Helper                    │
│  - Isolated microservice (Port 8080 internal)               │
│  - Strictly validates service parameter against whitelist   │
│  - Executes ONLY container.restart() on 'dimitri-test-app'  │
│  - Rejects arbitrary container names and shell commands     │
└──────────────────────────────┬──────────────────────────────┘
                               │
                      Docker Daemon Socket
                               ▼
              [Restart 'dimitri-test-app' Container]
```

---

## 3. Policy Whitelist Enforcement
All recovery actions must be explicitly authorized by `agent/policy.py`:
1. **Action Whitelist:** Only `restart_container` and `retry_health_check`.
2. **Service Whitelist:** Only `test-app` / `dimitri-test-app`.
3. **Disallowed Command Checks:** Rejects any input containing shell or system tokens (`rm`, `reboot`, `shutdown`, `exec`, `sudo`, etc.).

---

## 4. Network and Credential Protections
- All published ports strictly bind to `127.0.0.1` (loopback only).
- Grafana anonymous admin access is disabled (`GF_AUTH_ANONYMOUS_ENABLED=false`).
- Zero passwords, API keys, or private tokens in Git repositories.
