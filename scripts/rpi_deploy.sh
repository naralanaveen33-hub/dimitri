#!/usr/bin/env bash
# ==============================================================================
# Dimitri — Raspberry Pi 5 Automated Deployment Script
# ==============================================================================
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
REPO_ROOT="$(dirname "$SCRIPT_DIR")"

echo "======================================================================"
echo "Dimitri — Raspberry Pi 5 Deployment & Verification"
echo "======================================================================"

cd "$REPO_ROOT"

echo "[1/4] Checking host architecture..."
ARCH=$(uname -m)
echo "      Host Architecture: $ARCH"
if [[ "$ARCH" != "aarch64" && "$ARCH" != "arm64" ]]; then
    echo "[!] WARNING: Host architecture is $ARCH (expected aarch64 / arm64)."
else
    echo "[*] Architecture confirmed: $ARCH (ARM64 Native)"
fi

echo "[2/4] Building Docker images natively..."
docker compose build --pull

echo "[3/4] Starting Dimitri stack..."
docker compose up -d

echo "[4/4] Verifying health..."
sleep 5
"$SCRIPT_DIR/rpi_health_check.sh"

echo "======================================================================"
echo "[+] Dimitri stack deployed and verified successfully on $ARCH!"
echo "======================================================================"
