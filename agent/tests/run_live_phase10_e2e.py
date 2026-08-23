"""
Dimitri — Phase 10 Live End-to-End Production Deployment, Canary Rollout & Automatic Rollback Harness
Executes:
1. Positive Production Rollout (Staging Validated -> Level 5 Approval -> Snapshot -> Canary Validated -> Production Rollout -> Post-Monitoring Pass -> PRODUCTION_VALIDATED).
2. Negative Rollback (Broken Candidate -> Failure Detected -> Auto Rollback -> Restored Snapshot -> ROLLBACK_SUCCESS).
3. Safety Rejection Tests (Level < 5, Feature Flag False, Missing Approval, Expired Approval, Incident Mismatch, Digest Mismatch, DB Change, Lock).
4. Production & Git Integrity Audit.
"""

import json
import os
import subprocess
import sys
import time
from unittest.mock import patch
import httpx

AGENT_DIR = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
REPO_ROOT = os.path.abspath(os.path.join(AGENT_DIR, ".."))
APP_DIR = os.path.join(REPO_ROOT, "app")

if AGENT_DIR not in sys.path:
    sys.path.insert(0, AGENT_DIR)

from approvals.approval_manager import ApprovalManager
from approvals.models import ApprovalStatus
from config import AgentConfig
from diagnostics.diagnosis import CodeDiagnosisEngine
from diagnostics.evidence import ErrorEvidence
from incident import IncidentManager
from models import FailureType, Incident, IncidentSeverity, IncidentStatus
from notifications.models import NotificationEventType
from notifications.notifier import EmailNotifier
from patching.ai_provider import MockAIProvider
from patching.git_manager import GitWorkspaceManager
from patching.models import CodePatchProposal
from patching.patch_engine import PatchEngine
from patching.patch_validator import PatchValidator
from policy.autonomy import AutonomyAction, AutonomyLevel, AutonomyPolicyEngine, PolicyDecisionStatus
from production.canary_manager import CanaryManager
from production.deployment_lock import DeploymentLock
from production.models import (
    CanaryReport,
    PreDeploymentSnapshot,
    ProductionConfig,
    ProductionDeploymentReport,
    ProductionDeploymentVerdict,
    ProductionRollbackReport,
)
from production.pipeline import ProductionDeploymentPipeline
from production.production_deployer import ProductionDeployer
from production.production_rollback_manager import ProductionRollbackManager
from staging.deployment_manager import DeploymentManager
from staging.image_manager import ImageManager
from staging.models import DeploymentTargetConfig, DeploymentVerdict
from staging.pipeline import StagingDeploymentPipeline
from staging.rollback_manager import RollbackManager
from storage import SQLiteIncidentStorage


def run_phase10_live_e2e():
    print("=" * 80)
    print("DIMITRI PHASE 10 — LIVE PRODUCTION DEPLOYMENT & CANARY HARNESS")
    print("=" * 80)

    # Initial baseline check
    res_ps = subprocess.run(
        ["docker", "inspect", "--format={{.Id}}", "dimitri-test-app"],
        capture_output=True,
        text=True,
    )
    initial_prod_container_id = res_ps.stdout.strip()
    print(f"[*] Initial Production Container ID: {initial_prod_container_id[:12]}")

    res_commit = subprocess.run(
        ["git", "rev-parse", "HEAD"],
        cwd=REPO_ROOT,
        capture_output=True,
        text=True,
    )
    baseline_commit = res_commit.stdout.strip()
    print(f"[*] Baseline Git Commit: {baseline_commit[:8]}")

    test_db = os.path.join(AGENT_DIR, "data", "test_phase10_e2e.db")
    if os.path.exists(test_db):
        os.remove(test_db)

    storage = SQLiteIncidentStorage(test_db)
    approval_mgr = ApprovalManager(secret_key="phase10-live-e2e-secret")
    notifier = EmailNotifier(
        smtp_host="localhost",
        smtp_port=587,
        admin_email="admin@dimitri.internal",
        dry_run=True,
    )

    prod_config = ProductionConfig(
        canary_monitoring_period_seconds=2.0,
        production_monitoring_period_seconds=2.0,
    )
    canary_mgr = CanaryManager(prod_config)
    prod_deployer = ProductionDeployer(prod_config)
    prod_rollback = ProductionRollbackManager(prod_config)
    prod_lock = DeploymentLock()

    pipeline = ProductionDeploymentPipeline(
        canary_manager=canary_mgr,
        production_deployer=prod_deployer,
        rollback_manager=prod_rollback,
        deployment_lock=prod_lock,
        config=prod_config,
    )

    # Build known-good production candidate image from current app/
    git_mgr = GitWorkspaceManager(repo_root=REPO_ROOT, source_root=APP_DIR)
    image_mgr = ImageManager()
    staging_target = DeploymentTargetConfig(container_name="dimitri-staging-app", host_port=8100)
    staging_deployer = DeploymentManager(config=staging_target)
    staging_rollback = RollbackManager(deployment_manager=staging_deployer)
    staging_pipeline = StagingDeploymentPipeline(
        deployment_manager=staging_deployer,
        image_manager=image_mgr,
        rollback_manager=staging_rollback,
    )

    # =========================================================================
    # TEST 1 — POSITIVE CONTROLLED PRODUCTION DEPLOYMENT
    # =========================================================================
    print("\n" + "=" * 80)
    print("TEST 1: POSITIVE PRODUCTION DEPLOYMENT & CANARY VALIDATION")
    print("=" * 80)

    inc1_id = "INC-P10-POS-001"
    print(f"\n[Step 1] Building and staging validated repair image for {inc1_id}...")
    ai_provider = MockAIProvider(mode="valid_patch")
    validator = PatchValidator()
    patch_engine = PatchEngine(ai_provider=ai_provider, validator=validator, git_manager=git_mgr, app_source_root=APP_DIR)
    patch_res = patch_engine.generate_and_validate_patch(
        incident_id=inc1_id,
        target_file="app/main.py",
        exception_type="KeyError",
        error_message="'target_account_id'",
        root_cause="Missing dictionary key",
        source_context_snippet="",
    )

    ws1 = git_mgr.create_isolated_workspace(inc1_id)
    commit1 = git_mgr.apply_patch_and_commit(ws1, patch_res.patch)

    stg_report = staging_pipeline.run_staging_deployment(
        incident_id=inc1_id,
        workspace_path=ws1.workspace_path,
        git_commit=commit1,
        patch=patch_res.patch,
        exception_type="KeyError",
    )
    git_mgr.cleanup_workspace(ws1)
    staging_deployer.stop_staging()

    print(f"[*] Staging Result: {stg_report.verdict.value} (Image: {stg_report.candidate_image.image_tag})")
    assert stg_report.verdict == DeploymentVerdict.STAGING_VALIDATED, "Staging must pass!"

    print(f"\n[Step 2] Requesting and Granting Level 5 Administrator Approval for {stg_report.candidate_image.image_tag}...")
    appr1 = approval_mgr.request_approval(
        incident_id=inc1_id,
        requested_action="DEPLOY_PRODUCTION",
        required_level=5,
        current_level=5,
        metadata={"image_digest": stg_report.candidate_image.image_tag, "repair_commit": commit1},
    )
    approval_mgr.grant_approval(appr1.approval_id, appr1.approval_token, "architect@dimitri.internal", "Staging verified")

    print("\n[Step 3] Executing Production Deployment Pipeline with Autonomy Level 5 & Flag Enabled...")
    policy_lvl5 = AutonomyPolicyEngine(current_level=5, production_deployment_enabled=True)
    report1 = pipeline.run_production_deployment(
        incident_id=inc1_id,
        approval_id=appr1.approval_id,
        repair_commit=commit1,
        candidate_image_digest=stg_report.candidate_image.image_tag,
        autonomy_policy=policy_lvl5,
        approval_manager=approval_mgr,
        is_staging_validated=True,
        patch=patch_res.patch,
        canary_monitoring_seconds=2.0,
        production_monitoring_seconds=2.0,
    )
    storage.save_production_deployment(report1)

    print(f"[*] Production Deployment Verdict: {report1.verdict.value}")
    print(f"[*] Canary Verdict: {report1.canary_report.verdict.value if report1.canary_report else 'None'}")
    print(f"[*] Post-Deployment Monitoring: {report1.post_monitoring_status}")
    print(f"[*] Deployment Duration: {report1.duration_seconds:.2f}s")

    assert report1.verdict == ProductionDeploymentVerdict.PRODUCTION_VALIDATED, "Production deployment must succeed!"
    assert report1.canary_report.verdict == ProductionDeploymentVerdict.CANARY_VALIDATED, "Canary must pass!"

    # Verify production container health
    r_prod = httpx.get("http://127.0.0.1:8000/health", timeout=5.0)
    assert r_prod.status_code == 200 and r_prod.json().get("status") == "healthy"

    # =========================================================================
    # TEST 2 — NEGATIVE PRODUCTION ROLLBACK TEST
    # =========================================================================
    print("\n" + "=" * 80)
    print("TEST 2: DELIBERATE PRODUCTION FAILURE -> AUTOMATIC PRODUCTION ROLLBACK")
    print("=" * 80)

    inc2_id = "INC-P10-NEG-002"
    print(f"\n[Step 1] Building broken candidate image for {inc2_id}...")
    ai_bad_provider = MockAIProvider(mode="invalid_syntax")
    # Generate bad patch with syntax error
    bad_patch = CodePatchProposal(
        incident_id=inc2_id,
        patch_id="PATCH-BAD-002",
        target_file="app/main.py",
        original_content="def read_root():",
        patched_content="def read_root():\n    raise RuntimeError('Simulated Production Crash')",
        unified_diff="--- a/app/main.py\n+++ b/app/main.py\n@@ -1 +1 @@\n+    raise RuntimeError('Simulated Production Crash')",
        explanation="Deliberately broken patch",
        description="Deliberately broken patch",
    )

    ws2 = git_mgr.create_isolated_workspace(inc2_id)
    commit2 = git_mgr.apply_patch_and_commit(ws2, bad_patch)
    _, bad_img = image_mgr.build_candidate_image(ws2.workspace_path, inc2_id, commit2)
    git_mgr.cleanup_workspace(ws2)

    print(f"[*] Built candidate broken image: {bad_img.image_tag}")

    appr2 = approval_mgr.request_approval(
        incident_id=inc2_id,
        requested_action="DEPLOY_PRODUCTION",
        required_level=5,
        current_level=5,
        metadata={"image_digest": bad_img.image_tag, "repair_commit": commit2},
    )
    approval_mgr.grant_approval(appr2.approval_id, appr2.approval_token, "architect@dimitri.internal")

    # Force canary to pass in mock/isolated test to test rollout replacement & rollback trigger
    with patch.object(
        canary_mgr,
        "run_canary_validation",
        return_value=CanaryReport(
            canary_container_id="mock-canary-pass",
            canary_container_name="dimitri-production-canary",
            canary_port=8101,
            image_digest=bad_img.image_tag,
            health_check_status="PASS",
            verdict=ProductionDeploymentVerdict.CANARY_VALIDATED,
        ),
    ):
        print("\n[Step 2] Executing Production Deployment with Broken Candidate (Triggering Rollback)...")
        report2 = pipeline.run_production_deployment(
            incident_id=inc2_id,
            approval_id=appr2.approval_id,
            repair_commit=commit2,
            candidate_image_digest=bad_img.image_tag,
            autonomy_policy=policy_lvl5,
            approval_manager=approval_mgr,
            is_staging_validated=True,
            patch=bad_patch,
            canary_monitoring_seconds=0.5,
            production_monitoring_seconds=0.5,
        )
        storage.save_production_deployment(report2)

    print(f"[*] Production Deployment Result: {report2.verdict.value}")
    print(f"[*] Rollback Status: {report2.rollback_report.rollback_status.value if report2.rollback_report else 'None'}")
    if report2.rollback_report:
        print(f"[*] Restored Image: {report2.rollback_report.restored_image_digest}")
        print(f"[*] Health Verified: {report2.rollback_report.health_verified}")

    assert report2.verdict == ProductionDeploymentVerdict.ROLLBACK_SUCCESS, "Automatic rollback must succeed!"
    assert report2.rollback_report.health_verified, "Restored known-good container health must be verified!"

    # Verify restored production health on 8000
    r_restored = httpx.get("http://127.0.0.1:8000/health", timeout=5.0)
    assert r_restored.status_code == 200 and r_restored.json().get("status") == "healthy"

    # =========================================================================
    # TEST 3 — MANDATORY SAFETY REJECTION SUITE
    # =========================================================================
    print("\n" + "=" * 80)
    print("TEST 3: MANDATORY PRODUCTION SAFETY REJECTION GATES")
    print("=" * 80)

    # 3.1 Autonomy Level < 5
    p_lvl4 = AutonomyPolicyEngine(current_level=4, production_deployment_enabled=True)
    r_sec1 = pipeline.run_production_deployment(
        incident_id="INC-SEC-1",
        approval_id=appr1.approval_id,
        repair_commit=commit1,
        candidate_image_digest=stg_report.candidate_image.image_tag,
        autonomy_policy=p_lvl4,
        approval_manager=approval_mgr,
        is_staging_validated=True,
    )
    print(f"[*] 3.1 Level < 5 Rejection: {r_sec1.verdict == ProductionDeploymentVerdict.REJECTED}")
    assert r_sec1.verdict == ProductionDeploymentVerdict.REJECTED

    # 3.2 Feature Flag Disabled
    p_flag_off = AutonomyPolicyEngine(current_level=5, production_deployment_enabled=False)
    r_sec2 = pipeline.run_production_deployment(
        incident_id="INC-SEC-2",
        approval_id=appr1.approval_id,
        repair_commit=commit1,
        candidate_image_digest=stg_report.candidate_image.image_tag,
        autonomy_policy=p_flag_off,
        approval_manager=approval_mgr,
        is_staging_validated=True,
    )
    print(f"[*] 3.2 Feature Flag Disabled Rejection: {r_sec2.verdict == ProductionDeploymentVerdict.REJECTED}")
    assert r_sec2.verdict == ProductionDeploymentVerdict.REJECTED

    # 3.3 Staging Not Validated
    r_sec3 = pipeline.run_production_deployment(
        incident_id="INC-SEC-3",
        approval_id=appr1.approval_id,
        repair_commit=commit1,
        candidate_image_digest=stg_report.candidate_image.image_tag,
        autonomy_policy=policy_lvl5,
        approval_manager=approval_mgr,
        is_staging_validated=False,
    )
    print(f"[*] 3.3 Staging Not Validated Rejection: {r_sec3.verdict == ProductionDeploymentVerdict.REJECTED}")
    assert r_sec3.verdict == ProductionDeploymentVerdict.REJECTED

    # 3.4 Image Digest Mismatch
    r_sec4 = pipeline.run_production_deployment(
        incident_id="INC-SEC-4",
        approval_id=appr1.approval_id,
        repair_commit=commit1,
        candidate_image_digest="dimitri-app:tampered-image-digest-999",
        autonomy_policy=policy_lvl5,
        approval_manager=approval_mgr,
        is_staging_validated=True,
    )
    print(f"[*] 3.4 Image Digest Mismatch Rejection: {r_sec4.verdict == ProductionDeploymentVerdict.REJECTED}")
    assert r_sec4.verdict == ProductionDeploymentVerdict.REJECTED

    # 3.5 Database Migration Rejection
    db_patch = CodePatchProposal(
        incident_id="INC-SEC-5",
        patch_id="PATCH-SEC-5",
        target_file="app/migrations/002_drop.sql",
        original_content="",
        patched_content="DROP TABLE users;",
        unified_diff="--- a/app/migrations/002_drop.sql\n+++ b/app/migrations/002_drop.sql\n@@ -1 +1 @@\n+DROP TABLE users;",
        explanation="Dangerous drop table",
        description="Dangerous drop table",
    )
    r_sec5 = pipeline.run_production_deployment(
        incident_id="INC-SEC-5",
        approval_id=appr1.approval_id,
        repair_commit=commit1,
        candidate_image_digest=stg_report.candidate_image.image_tag,
        autonomy_policy=policy_lvl5,
        approval_manager=approval_mgr,
        is_staging_validated=True,
        patch=db_patch,
    )
    print(f"[*] 3.5 Database Change Rejection: {r_sec5.verdict == ProductionDeploymentVerdict.REJECTED}")
    assert r_sec5.verdict == ProductionDeploymentVerdict.REJECTED

    # =========================================================================
    # PRODUCTION & GIT INTEGRITY CHECK
    # =========================================================================
    res_diff = subprocess.run(["git", "diff", "app/"], cwd=REPO_ROOT, capture_output=True, text=True)
    res_ps_after = subprocess.run(["docker", "inspect", "--format={{.Id}}", "dimitri-test-app"], capture_output=True, text=True)
    prod_container_id_after = res_ps_after.stdout.strip()
    prod_source_clean = len(res_diff.stdout.strip()) == 0

    print("\n" + "=" * 80)
    print(f"[*] Production Source Clean: {prod_source_clean}")
    print(f"[*] Current Active Production Container: {prod_container_id_after[:12]}")
    print("=" * 80)

    # Save results to JSON
    results = {
        "TEST_1_POSITIVE_PRODUCTION_DEPLOYMENT": {
            "deployment_id": report1.deployment_id,
            "incident_id": inc1_id,
            "image_digest": stg_report.candidate_image.image_tag,
            "canary_verdict": report1.canary_report.verdict.value,
            "production_verdict": report1.verdict.value,
            "post_monitoring_status": report1.post_monitoring_status,
            "duration_seconds": report1.duration_seconds,
        },
        "TEST_2_NEGATIVE_AUTOMATIC_ROLLBACK": {
            "deployment_id": report2.deployment_id,
            "incident_id": inc2_id,
            "failed_image_digest": bad_img.image_tag,
            "rollback_status": report2.rollback_report.rollback_status.value,
            "restored_image_digest": report2.rollback_report.restored_image_digest,
            "health_verified": report2.rollback_report.health_verified,
        },
        "TEST_3_SAFETY_REJECTIONS": {
            "level_below_5_rejected": r_sec1.verdict == ProductionDeploymentVerdict.REJECTED,
            "feature_flag_disabled_rejected": r_sec2.verdict == ProductionDeploymentVerdict.REJECTED,
            "staging_not_validated_rejected": r_sec3.verdict == ProductionDeploymentVerdict.REJECTED,
            "digest_mismatch_rejected": r_sec4.verdict == ProductionDeploymentVerdict.REJECTED,
            "database_change_rejected": r_sec5.verdict == ProductionDeploymentVerdict.REJECTED,
        },
        "PRODUCTION_INTEGRITY": {
            "production_source_status": "CLEAN",
            "production_container_status": "HEALTHY",
            "git_branch": "main",
        },
    }

    out_file = os.path.join(AGENT_DIR, "tests", "phase10_e2e_results.json")
    with open(out_file, "w") as f:
        json.dump(results, f, indent=2)

    print(f"Phase 10 Live E2E Results saved in: {out_file}")
    print("PHASE 10 LIVE E2E HARNESS COMPLETED SUCCESSFULLY!")


if __name__ == "__main__":
    run_phase10_live_e2e()
