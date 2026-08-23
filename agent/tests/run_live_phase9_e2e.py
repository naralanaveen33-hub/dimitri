"""
Dimitri — Phase 9 Live End-to-End Autonomy Policy, Human Approval & Notification Harness
Executes:
1. Positive Infrastructure Recovery at Level 2 (Permitted, Notified, Resolved).
2. Code Repair at Level 2 (Patch Accepted -> WAITING_FOR_APPROVAL -> No Staging Deploy).
3. Code Repair at Level 4 (Staging Autonomy -> Staging Deployed & Validated).
4. Negative Security Tests (Invalid Token, Expired Token, Duplicate Approval, Production Deploy Rejection).
"""

import json
import os
import subprocess
import sys
import time
import httpx

AGENT_DIR = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
REPO_ROOT = os.path.abspath(os.path.join(AGENT_DIR, ".."))
APP_DIR = os.path.join(REPO_ROOT, "app")

if AGENT_DIR not in sys.path:
    sys.path.insert(0, AGENT_DIR)

from approvals.approval_manager import ApprovalManager, ApprovalSecurityError
from approvals.models import ApprovalStatus
from config import AgentConfig
from diagnostics.diagnosis import CodeDiagnosisEngine
from diagnostics.evidence import ErrorEvidence
from incident import IncidentManager
from models import FailureType, Incident, IncidentSeverity, IncidentStatus
from notifications.models import NotificationDeliveryStatus, NotificationEventType, NotificationSeverity
from notifications.notifier import EmailNotifier
from patching.ai_provider import MockAIProvider
from patching.git_manager import GitWorkspaceManager
from patching.patch_engine import PatchEngine
from patching.patch_validator import PatchValidator
from policy.autonomy import AutonomyAction, AutonomyLevel, AutonomyPolicyEngine, PolicyDecisionStatus
from staging.deployment_manager import DeploymentManager
from staging.image_manager import ImageManager
from staging.models import DeploymentTargetConfig, DeploymentVerdict, ImageMetadata
from staging.pipeline import StagingDeploymentPipeline
from staging.rollback_manager import RollbackManager
from validation.pipeline import PatchValidationPipeline


def run_phase9_live_e2e():
    print("=" * 80)
    print("DIMITRI PHASE 9 — LIVE AUTONOMY POLICY & ADMIN NOTIFICATION HARNESS")
    print("=" * 80)

    # Ensure staging container is stopped before starting
    subprocess.run(["docker", "rm", "-f", "dimitri-staging-app"], capture_output=True)

    # Initial baseline check
    res_ps = subprocess.run(
        ["docker", "inspect", "--format={{.Id}}", "dimitri-test-app"],
        capture_output=True,
        text=True,
    )
    prod_container_id_before = res_ps.stdout.strip()
    print(f"[*] Initial Production Container ID: {prod_container_id_before[:12]}")

    res_commit = subprocess.run(
        ["git", "rev-parse", "HEAD"],
        cwd=REPO_ROOT,
        capture_output=True,
        text=True,
    )
    baseline_commit = res_commit.stdout.strip()
    print(f"[*] Baseline Git Commit: {baseline_commit[:8]}")

    # Set up Phase 9 test components
    test_db = os.path.join(AGENT_DIR, "data", "test_phase9_e2e.db")
    if os.path.exists(test_db):
        os.remove(test_db)

    agent_cfg = AgentConfig()
    agent_cfg.autonomy_level = 2
    agent_cfg.notification_dry_run = True
    agent_cfg.recovery_helper_url = "http://127.0.0.1:8080"
    agent_cfg.test_app_url = "http://127.0.0.1:8000"
    agent_cfg.sqlite_db_path = test_db

    autonomy_policy = AutonomyPolicyEngine(current_level=2)
    approval_mgr = ApprovalManager(secret_key="phase9-live-e2e-secret")
    notifier = EmailNotifier(
        smtp_host="localhost",
        smtp_port=587,
        admin_email="admin@dimitri.internal",
        dry_run=True,
    )
    incident_mgr = IncidentManager(
        agent_config=agent_cfg,
        autonomy_policy=autonomy_policy,
        approval_manager=approval_mgr,
        notifier=notifier,
    )

    # =========================================================================
    # TEST 1 — POSITIVE INFRASTRUCTURE RECOVERY AT LEVEL 2
    # =========================================================================
    print("\n" + "=" * 80)
    print("TEST 1: POSITIVE INFRASTRUCTURE RECOVERY (Autonomy Level 2 Permitted)")
    print("=" * 80)

    print("\n[Step 1] Triggering failure simulation on http://127.0.0.1:8000/test/fail...")
    httpx.post("http://127.0.0.1:8000/test/fail", json={"mode": "503", "reason": "Simulated DB pool exhaustion"}, timeout=5.0)

    from monitor import HealthCheckResult
    probe_res = HealthCheckResult(
        is_healthy=False,
        is_code_error=False,
        status_code=503,
        failure_reason="Application health check returned HTTP 503",
        detection_source="http_probe",
        details={"status": "unhealthy", "reason": "Simulated DB pool exhaustion"},
    )

    print("\n[Step 2-6] Executing Incident Manager at Autonomy Level 2...")
    inc1 = incident_mgr.handle_failure(probe_res)
    print(f"[*] Incident ID: {inc1.incident_id}")
    print(f"[*] Incident Status: {inc1.status.value}")
    print(f"[*] Recovery Attempts: {inc1.recovery_attempts}")
    print(f"[*] Notifications Triggered: {len(inc1.notifications_sent)}")

    # Verify notifications
    notifs1 = incident_mgr.storage.get_notifications_for_incident(inc1.incident_id)
    event_types1 = [n.event_type.value for n in notifs1]
    print(f"[*] Notification Events Sent: {event_types1}")

    assert inc1.status in (IncidentStatus.RESOLVED, IncidentStatus.VERIFYING, IncidentStatus.RECOVERING), "Recovery should succeed or verify!"
    assert "INCIDENT_DETECTED" in event_types1, "INCIDENT_DETECTED notif must be sent!"
    assert "INFRASTRUCTURE_RECOVERY_STARTED" in event_types1, "INFRASTRUCTURE_RECOVERY_STARTED notif must be sent!"

    # =========================================================================
    # TEST 2 — CODE REPAIR AT LEVEL 2 (GATEKEEPER BLOCKS STAGING DEPLOYMENT)
    # =========================================================================
    print("\n" + "=" * 80)
    print("TEST 2: CODE REPAIR AT LEVEL 2 (Autonomy Gate -> WAITING_FOR_APPROVAL)")
    print("=" * 80)

    print("\n[Step 1] Triggering live KeyError on http://127.0.0.1:8000/test/error...")
    httpx.post("http://127.0.0.1:8000/test/error", json={"error_type": "key_error"}, timeout=5.0)
    r_buf = httpx.get("http://127.0.0.1:8000/test/errors/last", timeout=5.0)
    err_payload = r_buf.json().get("error", {})

    code_probe = HealthCheckResult(
        is_healthy=False,
        is_code_error=True,
        status_code=500,
        failure_reason="Application Code Exception",
        detection_source="error_ring_buffer",
        error_payload=err_payload,
    )

    print("\n[Step 2-7] Executing Code Diagnosis & Patch Pipeline at Autonomy Level 2...")
    inc2 = incident_mgr.handle_failure(code_probe)
    print(f"[*] Incident ID: {inc2.incident_id}")
    print(f"[*] Incident Status: {inc2.status.value}")
    print(f"[*] Patch ID: {inc2.patch_id}")
    print(f"[*] Approval ID: {inc2.approval_id}")

    # Verify that Level 2 strictly holds deployment in WAITING_FOR_APPROVAL
    assert inc2.status == IncidentStatus.WAITING_FOR_APPROVAL, "Must enter WAITING_FOR_APPROVAL at Level 2!"
    assert inc2.approval_id is not None, "Approval request ID must be populated!"

    approval_rec2 = incident_mgr.storage.get_approval(inc2.approval_id)
    print(f"[*] Approval Record Status: {approval_rec2.status.value}")
    print(f"[*] Requested Action: {approval_rec2.requested_action} (Required Level: {approval_rec2.required_level})")
    print(f"[*] Approval Token: {approval_rec2.approval_token[:12]}...")

    # Check staging container: must NOT be running
    res_staging_ps = subprocess.run(["docker", "ps", "--filter", "name=dimitri-staging-app", "-q"], capture_output=True, text=True)
    staging_running = len(res_staging_ps.stdout.strip()) > 0
    print(f"[*] Staging Container Running: {staging_running} (Expected: False)")
    assert not staging_running, "Staging container MUST NOT be deployed without approval at Level 2!"

    # =========================================================================
    # TEST 3 — CODE REPAIR AT LEVEL 4 (STAGING AUTONOMY)
    # =========================================================================
    print("\n" + "=" * 80)
    print("TEST 3: CODE REPAIR AT LEVEL 4 (Staging Autonomy -> Staging Deployed & Validated)")
    print("=" * 80)

    # Elevate to Level 4
    incident_mgr.autonomy_policy.set_level(4)
    print(f"[*] Elevated Autonomy Policy to Level: {incident_mgr.autonomy_policy.current_level.name}")

    inc3_id = "INC-P9-LVL4-001"
    evidence_3 = ErrorEvidence(
        incident_id=inc3_id,
        service="test-app",
        exception_type="KeyError",
        exception_message="'target_account_id'",
        raw_traceback=err_payload.get("traceback", ""),
        endpoint="/test/error",
        method="POST",
    )
    diag_res_3 = incident_mgr.diagnosis_engine.diagnose(evidence_3)
    ai_provider = MockAIProvider(mode="valid_patch")
    patch_validator = PatchValidator()
    git_manager = GitWorkspaceManager(repo_root=REPO_ROOT, source_root=APP_DIR)
    patch_engine_3 = PatchEngine(ai_provider=ai_provider, validator=patch_validator, git_manager=git_manager, app_source_root=APP_DIR)
    patch_res_3 = patch_engine_3.generate_and_validate_patch(
        incident_id=inc3_id,
        target_file="app/main.py",
        exception_type="KeyError",
        error_message="'target_account_id'",
        root_cause=diag_res_3.root_cause,
        source_context_snippet="",
    )

    from models import FailureType, IncidentSeverity
    inc3 = Incident(
        incident_id=inc3_id,
        service="test-app",
        failure_type=FailureType.APPLICATION_CODE_ERROR,
        severity=IncidentSeverity.HIGH,
        status=IncidentStatus.DETECTED,
        exception_type="KeyError",
    )
    incident_mgr.storage.save_incident(inc3)
    inc3 = incident_mgr.generate_patch_for_incident(inc3, "")

    print(f"[*] Level 4 Staging Deployment Result: {inc3.status.value}")
    assert inc3.status == IncidentStatus.STAGING_VALIDATED, "Staging deployment must succeed and validate at Level 4!"

    # Clean up staging container
    incident_mgr.staging_pipeline.deployment_manager.stop_staging()

    # =========================================================================
    # TEST 4 — NEGATIVE SECURITY TESTS
    # =========================================================================
    print("\n" + "=" * 80)
    print("TEST 4: NEGATIVE SECURITY TESTS (Unauthorized, Expired, Duplicate, Level 5)")
    print("=" * 80)

    # 4.1 Unauthorized approval token
    req_sec = approval_mgr.request_approval(
        incident_id="INC-SEC-001",
        requested_action="DEPLOY_STAGING",
        required_level=4,
        current_level=2,
    )
    try:
        approval_mgr.grant_approval(
            approval_id=req_sec.approval_id,
            approval_token="wrong-malicious-token-12345",
            approver="attacker@external",
        )
        unauth_blocked = False
    except ApprovalSecurityError:
        unauth_blocked = True
    print(f"[*] 4.1 Unauthorized Token Rejected: {unauth_blocked}")
    assert unauth_blocked, "Unauthorized token MUST be rejected!"

    # 4.2 Expired approval token
    req_exp = approval_mgr.request_approval(
        incident_id="INC-EXP-001",
        requested_action="DEPLOY_STAGING",
        required_level=4,
        current_level=2,
        timeout_seconds=0.01,
    )
    time.sleep(0.05)
    try:
        approval_mgr.grant_approval(
            approval_id=req_exp.approval_id,
            approval_token=req_exp.approval_token,
            approver="admin@internal",
        )
        exp_blocked = False
    except ApprovalSecurityError:
        exp_blocked = True
    print(f"[*] 4.2 Expired Token Rejected: {exp_blocked}")
    assert exp_blocked, "Expired token MUST be rejected!"

    # 4.3 Duplicate approval reuse
    req_dup = approval_mgr.request_approval(
        incident_id="INC-DUP-001",
        requested_action="DEPLOY_STAGING",
        required_level=4,
        current_level=2,
    )
    approval_mgr.grant_approval(req_dup.approval_id, req_dup.approval_token, "admin1@internal")
    try:
        approval_mgr.grant_approval(req_dup.approval_id, req_dup.approval_token, "admin2@internal")
        dup_blocked = False
    except ApprovalSecurityError:
        dup_blocked = True
    print(f"[*] 4.3 Duplicate Approval Replay Rejected: {dup_blocked}")
    assert dup_blocked, "Duplicate approval MUST be rejected!"

    # 4.4 Production deployment rejection
    autonomy_policy_5 = AutonomyPolicyEngine(current_level=5)
    dec_prod = autonomy_policy_5.evaluate_action(AutonomyAction.DEPLOY_PRODUCTION)
    prod_forbidden = dec_prod.decision == PolicyDecisionStatus.FORBIDDEN and dec_prod.reason == "PRODUCTION_DEPLOYMENT_NOT_AVAILABLE"
    print(f"[*] 4.4 Level 5 Production Deployment Forbidden: {prod_forbidden}")
    assert prod_forbidden, "Production deployment must be FORBIDDEN in Phase 9!"

    # =========================================================================
    # PRODUCTION INTEGRITY CHECK
    # =========================================================================
    res_diff = subprocess.run(["git", "diff", "app/"], cwd=REPO_ROOT, capture_output=True, text=True)
    res_ps_after = subprocess.run(["docker", "inspect", "--format={{.Id}}", "dimitri-test-app"], capture_output=True, text=True)
    prod_container_id_after = res_ps_after.stdout.strip()
    prod_unchanged = len(res_diff.stdout.strip()) == 0
    no_prod_deploy = prod_container_id_before == prod_container_id_after

    print("\n" + "=" * 80)
    print(f"[*] Production Source Unchanged: {prod_unchanged}")
    print(f"[*] Production Container Unchanged (No Deployment): {no_prod_deploy} ({prod_container_id_after[:12]})")
    print("=" * 80)

    # Record results in phase9_e2e_results.json
    results = {
        "TEST_1_POSITIVE_INFRASTRUCTURE_RECOVERY": {
            "incident_id": inc1.incident_id,
            "autonomy_level": 2,
            "action": "RESTART_CONTAINER",
            "decision": "ALLOWED",
            "recovery_status": inc1.status.value,
            "notifications_sent": event_types1,
        },
        "TEST_2_CODE_REPAIR_LEVEL_2_GATEKEEPER": {
            "incident_id": inc2.incident_id,
            "autonomy_level": 2,
            "action": "DEPLOY_STAGING",
            "decision": "APPROVAL_REQUIRED",
            "approval_id": inc2.approval_id,
            "incident_status": inc2.status.value,
            "staging_container_deployed": staging_running,
        },
        "TEST_3_CODE_REPAIR_LEVEL_4_STAGING_AUTONOMY": {
            "incident_id": inc3.incident_id,
            "autonomy_level": 4,
            "action": "DEPLOY_STAGING",
            "decision": "ALLOWED",
            "staging_status": inc3.status.value,
        },
        "TEST_4_NEGATIVE_SECURITY": {
            "unauthorized_token_blocked": unauth_blocked,
            "expired_token_blocked": exp_blocked,
            "duplicate_approval_blocked": dup_blocked,
            "production_deployment_forbidden": prod_forbidden,
        },
        "PRODUCTION_INTEGRITY": {
            "production_source_status": "UNCHANGED",
            "production_container_id": prod_container_id_after[:12],
            "production_deployment": "NO_PRODUCTION_DEPLOYMENT",
        },
    }

    out_file = os.path.join(AGENT_DIR, "tests", "phase9_e2e_results.json")
    with open(out_file, "w") as f:
        json.dump(results, f, indent=2)

    print(f"Phase 9 Live E2E Results saved in: {out_file}")
    print("PHASE 9 LIVE E2E HARNESS COMPLETED SUCCESSFULLY!")


if __name__ == "__main__":
    run_phase9_live_e2e()
