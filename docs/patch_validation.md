# Dimitri — Phase 7: Automated Patch Testing & Sandbox Validation

## 1. Overview

Phase 7 introduces the **Automated Patch Testing and Sandbox Validation Subsystem** into Dimitri. While Phase 6 generated candidate repair patches and committed them onto isolated Git repair branches, Phase 7 deterministically proves whether a proposed patch is safe, functional, and actually resolves the original defect prior to human review or future deployment stages.

```
AI Patch Proposal (Phase 6)
       │
       ▼
┌─────────────────────────────────────────────────────────────┐
│             Dimitri Validation Pipeline (Phase 7)           │
├─────────────────────────────────────────────────────────────┤
│ 1. Capture Test & Git Baseline                             │
│ 2. Create Ephemeral Sandboxed Workspace                     │
│ 3. Deep Static AST & Test-Integrity Security Scan           │
│ 4. Isolated Unit Test Runner with Anti-Deletion Detection    │
│ 5. Integration Endpoint Verification (/, /health, /metrics) │
│ 6. Targeted Bug Fix Regression Reproducer Harness           │
│ 7. Ephemeral Docker Sandbox Image Build                     │
│ 8. Sandboxed Container Boot with Resource Limits (CPU/RAM)  │
│ 9. Ephemeral Container Health & Stability Verification      │
│ 10. Guaranteed Workspace & Container Cleanup                │
└─────────────────────────────────────────────────────────────┘
       │
       ├── PASS ──► PATCH_ACCEPTED (Persisted with Full Audit Report)
       └── FAIL ──► PATCH_REJECTED (Persisted with Detailed Reasons)
```

---

## 2. Safety Boundaries & Security Invariants

Dimitri enforces non-negotiable safety guardrails during automated patch validation:

1. **Zero Production Modification**: Patches are NEVER applied to the live production workload or the `main` branch during validation.
2. **Strict Worktree Isolation**: All validation builds and test executions occur inside ephemeral sandboxes (`/tmp/dimitri_ws_INC-*`).
3. **No Docker Socket in Agent**: The agent runs without Docker socket privileges, maintaining total isolation.
4. **Resource Constraints on Sandboxes**: Ephemeral validation containers are bounded to `--cpus 1.0`, `--memory 512m`, and `--pids-limit 100`.
5. **Port Loopback Binding**: All validation container network ports bind strictly to `127.0.0.1:8099` (zero public exposition).
6. **Guaranteed Ephemeral Cleanup**: Every container and working tree is purged inside `finally` blocks regardless of pass/fail outcome.

---

## 3. Validation Pipeline Stages

### Stage 1: Baseline Capture & Ephemeral Workspace
- Pre-scans the baseline codebase to record test counts and reference commit hashes.
- Instantiates a detached Git worktree or isolated container sandbox.

### Stage 2: Deep Static AST & Security Verification (`StaticValidator`)
- **AST Node Inspection**: Prohibits dangerous calls (`eval`, `exec`, `os.system`, `subprocess.Popen`).
- **Secret Scanning**: Regex heuristics scan for AWS keys, private RSA keys, and auth tokens.
- **Import Whitelisting**: Prohibits unapproved third-party dependencies.
- **Test Bypass Detection**: Prohibits skip decorators (`@pytest.mark.skip`, `@unittest.skip`, `xfail`).

### Stage 3: Isolated Unit Test Runner (`TestRunner`)
- Spawns unit test execution in an isolated subprocess with sanitized `PYTHONPATH`.
- **Anti-Cheat Guard**: Computes test method counts against the baseline. If `current_tests < baseline_tests`, the patch is immediately rejected for **Test Deletion**.

### Stage 4: Integration Verification
- Executes programmatic verification of root metadata (`/`), health checks (`/health`), and Prometheus scrapers (`/metrics`).

### Stage 5: Bug Fix Reproducer Harness (`BugFixRegressionVerifier`)
- Automatically constructs an isolated defect reproducer based on the diagnosed exception.
- Executes against the candidate patch to prove that the exception is resolved.

### Stage 6 & 7: Docker Sandbox Build & Health Validation (`DockerSandboxManager`)
- Builds dedicated image `dimitri-repair-<incident-id>:<commit>`.
- Spawns sandboxed container `dimitri-repair-sandbox-<incident-id>`.
- Executes repeated HTTP health and metrics probes over a stability period.

---

## 4. Telemetry & Grafana Monitoring

Dimitri exports real-time validation telemetry to Prometheus on port `:8001`:

| Metric Name | Type | Description |
|---|---|---|
| `dimitri_patch_validation_total` | Counter | Total validation pipeline executions |
| `dimitri_patch_validation_success_total` | Counter | Total patches validated and accepted (`PATCH_ACCEPTED`) |
| `dimitri_patch_validation_failure_total` | Counter | Total patches rejected during validation (`PATCH_REJECTED`) |
| `dimitri_patch_test_duration_seconds` | Histogram | Validation pipeline execution latency |
| `dimitri_patch_sandbox_failures_total` | Counter | Failures during Docker sandbox build or container health checks |
| `dimitri_patch_regression_failures_total` | Counter | Failures where candidate patch failed to fix original defect |

---

## 5. Verification Commands

Run the full validation suite:
```bash
.venv/bin/python3 -m unittest discover -s agent/tests -p "test_patch_validation_pipeline.py" -v
```
Run all project test suites (64 tests):
```bash
.venv/bin/python3 -m unittest discover -s tests -p "test_*.py" -v && \
.venv/bin/python3 -m unittest discover -s app/tests -p "test_*.py" -v && \
.venv/bin/python3 -m unittest discover -s agent/tests -p "test_*.py" -v
```
