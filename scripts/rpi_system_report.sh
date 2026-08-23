#!/usr/bin/env bash
# ==============================================================================
# Dimitri — Host & Hardware System Diagnostic Reporter
# ==============================================================================
set -euo pipefail

echo "======================================================================"
echo "DIMITRI SYSTEM DIAGNOSTIC REPORT"
echo "======================================================================"

echo "[1] Host Identification:"
echo "    Hostname: $(hostname)"
echo "    OS: $(uname -s)"
echo "    Kernel: $(uname -r)"
echo "    Architecture: $(uname -m)"
echo "    Uptime: $(uptime)"

echo ""
echo "[2] CPU & Memory Resources:"
if command -v sysctl >/dev/null 2>&1; then
    echo "    CPU Model: $(sysctl -n machdep.cpu.brand_string 2>/dev/null || uname -p)"
    echo "    CPU Cores: $(sysctl -n hw.ncpu 2>/dev/null || nproc 2>/dev/null || echo 'Unknown')"
fi
if command -v free >/dev/null 2>&1; then
    free -h
elif command -v vm_stat >/dev/null 2>&1; then
    vm_stat | head -n 5
fi

echo ""
echo "[3] Storage Utilization:"
df -h .

echo ""
echo "[4] Docker Container Status & Resources:"
docker ps --format "table {{.Names}}\t{{.Status}}\t{{.Ports}}"
echo ""
docker stats --no-stream --format "table {{.Name}}\t{{.CPUPerc}}\t{{.MemUsage}}\t{{.NetIO}}\t{{.BlockIO}}"
