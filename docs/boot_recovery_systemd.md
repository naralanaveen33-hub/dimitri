# Dimitri — Phase 11: Boot Recovery & Systemd Architecture

## 1. Systemd Service Unit (`dimitri.service`)

The systemd unit configuration ensures Dimitri automatically starts and returns to a healthy state after host boot, reboot, or power restoration.

```ini
[Unit]
Description=Dimitri — Autonomous Self-Healing Server Daemon Stack
Documentation=https://github.com/dimitri-core/dimitri
Requires=docker.service
After=docker.service network-online.target
Wants=network-online.target

[Service]
Type=oneshot
RemainAfterExit=yes
WorkingDirectory=/opt/dimitri
ExecStart=/usr/bin/docker compose up -d
ExecStop=/usr/bin/docker compose down
ExecReload=/usr/bin/docker compose restart
Restart=on-failure
RestartSec=10s
TimeoutStartSec=300
TimeoutStopSec=60
Environment="PATH=/usr/local/sbin:/usr/local/bin:/usr/sbin:/usr/bin:/sbin:/bin"

[Install]
WantedBy=multi-user.target
```

---

## 2. Boot Recovery Lifecycle & Time Measurement

1. **Boot Initialization**: Kernel boots $\rightarrow$ `systemd` reaches `multi-user.target`.
2. **Docker Dependency**: `docker.service` starts and verifies socket availability.
3. **Service Launch**: `dimitri.service` runs `docker compose up -d`.
4. **Health Check Return**: Internal container health checks probe `/health` and report healthy within 15–25 seconds.
5. **Incident Continuity**: The Dimitri agent connects to the SQLite database and resumes monitoring without loss of previous incident history.
