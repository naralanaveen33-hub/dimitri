# Dimitri Systemd Service Configuration (Raspberry Pi 5 / Debian ARM64)

This directory contains the systemd unit file to enable autonomous boot recovery for the Dimitri server stack on Raspberry Pi 5.

## Installation & Enablement Steps

1. **Copy Service Unit File**:
   ```bash
   sudo cp systemd/dimitri.service /etc/systemd/system/dimitri.service
   sudo chmod 644 /etc/systemd/system/dimitri.service
   ```

2. **Ensure Working Directory Exists & Permissions**:
   ```bash
   # If repository is cloned to /opt/dimitri:
   sudo chown -R $USER:$USER /opt/dimitri
   ```

3. **Reload systemd Daemon & Enable Service**:
   ```bash
   sudo systemctl daemon-reload
   sudo systemctl enable dimitri.service
   ```

4. **Start Service**:
   ```bash
   sudo systemctl start dimitri.service
   ```

5. **Verify Status & Health**:
   ```bash
   sudo systemctl status dimitri.service
   systemctl is-enabled dimitri.service
   systemctl is-active dimitri.service
   ```

6. **Boot Recovery Test Procedure**:
   - Reboot host: `sudo reboot`
   - After boot, check service return: `systemctl status dimitri.service`
   - Verify all 6 Docker containers are running and healthy.
