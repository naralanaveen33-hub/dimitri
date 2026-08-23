#!/usr/bin/env bash
# ==============================================================================
# Dimitri — Full Stack Health & Metric Probe Script
# ==============================================================================
set -euo pipefail

echo "--- Checking Test App (:8000) ---"
APP_CODE=$(curl -s -o /dev/null -w "%{http_code}" http://127.0.0.1:8000/health)
if [[ "$APP_CODE" == "200" ]]; then
    echo "[+] Test App: HEALTHY (HTTP 200)"
else
    echo "[-] Test App: FAILED (HTTP $APP_CODE)"
    exit 1
fi

echo "--- Checking Dimitri Agent (:8001) ---"
AGENT_CODE=$(curl -s -o /dev/null -w "%{http_code}" http://127.0.0.1:8001/metrics)
if [[ "$AGENT_CODE" == "200" ]]; then
    echo "[+] Agent Metrics: HEALTHY (HTTP 200)"
else
    echo "[-] Agent Metrics: FAILED (HTTP $AGENT_CODE)"
    exit 1
fi

echo "--- Checking Recovery Helper (:8080) ---"
HELPER_CODE=$(curl -s -o /dev/null -w "%{http_code}" http://127.0.0.1:8080/health)
if [[ "$HELPER_CODE" == "200" ]]; then
    echo "[+] Recovery Helper: HEALTHY (HTTP 200)"
else
    echo "[-] Recovery Helper: FAILED (HTTP $HELPER_CODE)"
    exit 1
fi

echo "--- Checking Prometheus (:9090) ---"
PROM_CODE=$(curl -s -o /dev/null -w "%{http_code}" http://127.0.0.1:9090/-/healthy)
if [[ "$PROM_CODE" == "200" ]]; then
    echo "[+] Prometheus: HEALTHY (HTTP 200)"
else
    echo "[-] Prometheus: FAILED (HTTP $PROM_CODE)"
    exit 1
fi

echo "--- Checking Prometheus Scrape Targets ---"
TARGETS_JSON=$(curl -s http://127.0.0.1:9090/api/v1/targets || echo "{}")
ACTIVE_TARGETS=$(echo "$TARGETS_JSON" | grep -o '"health":"up"' | wc -l | tr -d ' ')
echo "[+] Prometheus Active Scrape Targets UP: $ACTIVE_TARGETS"

echo "--- Checking Grafana (:3000) ---"
GRAFANA_CODE=$(curl -s -o /dev/null -w "%{http_code}" http://127.0.0.1:3000/api/health)
if [[ "$GRAFANA_CODE" == "200" ]]; then
    echo "[+] Grafana: HEALTHY (HTTP 200)"
else
    echo "[-] Grafana: FAILED (HTTP $GRAFANA_CODE)"
    exit 1
fi

echo "--- Checking Node Exporter (:9100) ---"
NODE_CODE=$(curl -s -o /dev/null -w "%{http_code}" http://127.0.0.1:9100/metrics)
if [[ "$NODE_CODE" == "200" ]]; then
    echo "[+] Node Exporter: HEALTHY (HTTP 200)"
else
    echo "[-] Node Exporter: FAILED (HTTP $NODE_CODE)"
    exit 1
fi

echo "======================================================================"
echo "[+] ALL 6 CORE DIMITRI SERVICES ARE HEALTHY & PROBING SUCCESSFULLY!"
echo "======================================================================"
