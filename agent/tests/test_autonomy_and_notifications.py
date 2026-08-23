"""
Dimitri — Self-Healing Server (Phase 9)
Comprehensive Unit & Integration Test Suite for Autonomy Policy, Approvals, and Notifications
"""

import os
import smtplib
import sys
import tempfile
import time
import unittest
from unittest.mock import MagicMock, patch

AGENT_DIR = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
if AGENT_DIR not in sys.path:
    sys.path.insert(0, AGENT_DIR)

from approvals.approval_manager import ApprovalManager, ApprovalSecurityError
from approvals.models import ApprovalRecord, ApprovalStatus
from notifications.models import (
    NotificationDeliveryStatus,
    NotificationEventType,
    NotificationRecord,
    NotificationSeverity,
)
from notifications.notifier import EmailNotifier
from notifications.sanitizer import NotificationSanitizer
from policy.autonomy import (
    AutonomyAction,
    AutonomyLevel,
    AutonomyPolicyEngine,
    PolicyDecisionStatus,
)
from storage import SQLiteIncidentStorage


class TestAutonomyAndNotifications(unittest.TestCase):

    def setUp(self):
        self.temp_dir = tempfile.TemporaryDirectory()
        self.db_path = os.path.join(self.temp_dir.name, "test_dimitri.db")
        self.storage = SQLiteIncidentStorage(self.db_path)
        self.policy = AutonomyPolicyEngine(current_level=2)
        self.approvals = ApprovalManager(secret_key="test-secret-key-12345")
        self.notifier = EmailNotifier(
            smtp_host="localhost",
            smtp_port=587,
            admin_email="admin@dimitri.internal",
            dry_run=True,
            dedup_cooldown_seconds=5.0,
            max_retries=3,
        )

    def tearDown(self):
        self.temp_dir.cleanup()

    # 1. Test Autonomy Level 1 (Detect Only)
    def test_01_autonomy_level_1(self):
        policy = AutonomyPolicyEngine(current_level=1)
        self.assertEqual(policy.current_level, AutonomyLevel.DETECT)
        d_detect = policy.evaluate_action(AutonomyAction.DETECT_INCIDENT)
        self.assertEqual(d_detect.decision, PolicyDecisionStatus.ALLOWED)
        d_restart = policy.evaluate_action(AutonomyAction.RESTART_CONTAINER)
        self.assertEqual(d_restart.decision, PolicyDecisionStatus.APPROVAL_REQUIRED)
        d_stage = policy.evaluate_action(AutonomyAction.DEPLOY_STAGING)
        self.assertEqual(d_stage.decision, PolicyDecisionStatus.APPROVAL_REQUIRED)

    # 2. Test Autonomy Level 2 (Infrastructure Recovery)
    def test_02_autonomy_level_2(self):
        policy = AutonomyPolicyEngine(current_level=2)
        self.assertEqual(policy.current_level, AutonomyLevel.INFRASTRUCTURE_RECOVERY)
        d_restart = policy.evaluate_action(AutonomyAction.RESTART_CONTAINER)
        self.assertEqual(d_restart.decision, PolicyDecisionStatus.ALLOWED)
        d_patch = policy.evaluate_action(AutonomyAction.GENERATE_PATCH)
        self.assertEqual(d_patch.decision, PolicyDecisionStatus.APPROVAL_REQUIRED)
        d_stage = policy.evaluate_action(AutonomyAction.DEPLOY_STAGING)
        self.assertEqual(d_stage.decision, PolicyDecisionStatus.APPROVAL_REQUIRED)

    # 3. Test Autonomy Level 3 (Code Patch Generation)
    def test_03_autonomy_level_3(self):
        policy = AutonomyPolicyEngine(current_level=3)
        self.assertEqual(policy.current_level, AutonomyLevel.CODE_PATCH_GENERATION)
        d_patch = policy.evaluate_action(AutonomyAction.GENERATE_PATCH)
        self.assertEqual(d_patch.decision, PolicyDecisionStatus.ALLOWED)
        d_val = policy.evaluate_action(AutonomyAction.VALIDATE_PATCH)
        self.assertEqual(d_val.decision, PolicyDecisionStatus.ALLOWED)
        d_stage = policy.evaluate_action(AutonomyAction.DEPLOY_STAGING)
        self.assertEqual(d_stage.decision, PolicyDecisionStatus.APPROVAL_REQUIRED)

    # 4. Test Autonomy Level 4 (Staging Autonomy)
    def test_04_autonomy_level_4(self):
        policy = AutonomyPolicyEngine(current_level=4)
        self.assertEqual(policy.current_level, AutonomyLevel.STAGING_AUTONOMY)
        d_stage = policy.evaluate_action(AutonomyAction.DEPLOY_STAGING)
        self.assertEqual(d_stage.decision, PolicyDecisionStatus.ALLOWED)
        d_roll = policy.evaluate_action(AutonomyAction.ROLLBACK_STAGING)
        self.assertEqual(d_roll.decision, PolicyDecisionStatus.ALLOWED)

    # 5. Test Autonomy Level 5 (Production Autonomy is Disabled in Phase 9)
    def test_05_autonomy_level_5_disabled_in_phase_9(self):
        policy = AutonomyPolicyEngine(current_level=5)
        self.assertEqual(policy.current_level, AutonomyLevel.PRODUCTION_AUTONOMY)
        d_prod = policy.evaluate_action(AutonomyAction.DEPLOY_PRODUCTION)
        self.assertEqual(d_prod.decision, PolicyDecisionStatus.FORBIDDEN)
        self.assertIn(d_prod.reason, ["PRODUCTION_DEPLOYMENT_NOT_AVAILABLE", "PRODUCTION_DEPLOYMENT_NOT_ALLOWED"])

    # 6. Test Invalid Autonomy Level Handling
    def test_06_invalid_autonomy_level(self):
        policy_invalid = AutonomyPolicyEngine(current_level=99)
        self.assertEqual(policy_invalid.current_level, AutonomyLevel.INFRASTRUCTURE_RECOVERY)
        policy_str = AutonomyPolicyEngine(current_level="not_a_number")
        self.assertEqual(policy_str.current_level, AutonomyLevel.INFRASTRUCTURE_RECOVERY)

    # 7. Test Action Below Current Level
    def test_07_action_below_current_level(self):
        policy = AutonomyPolicyEngine(current_level=4)
        dec = policy.evaluate_action(AutonomyAction.RESTART_CONTAINER)
        self.assertEqual(dec.decision, PolicyDecisionStatus.ALLOWED)

    # 8. Test Action Above Current Level
    def test_08_action_above_current_level(self):
        policy = AutonomyPolicyEngine(current_level=2)
        dec = policy.evaluate_action(AutonomyAction.DEPLOY_STAGING)
        self.assertEqual(dec.decision, PolicyDecisionStatus.APPROVAL_REQUIRED)
        self.assertEqual(dec.required_level, AutonomyLevel.STAGING_AUTONOMY)

    # 9. Test Approval Creation
    def test_09_approval_creation(self):
        req = self.approvals.request_approval(
            incident_id="INC-TEST-001",
            requested_action="DEPLOY_STAGING",
            required_level=4,
            current_level=2,
            timeout_seconds=60.0,
        )
        self.assertIsNotNone(req.approval_id)
        self.assertIsNotNone(req.approval_token)
        self.assertEqual(req.status, ApprovalStatus.PENDING)
        self.assertFalse(req.is_expired())

        # Test SQLite Persistence
        self.storage.save_approval(req)
        retrieved = self.storage.get_approval(req.approval_id)
        self.assertIsNotNone(retrieved)
        self.assertEqual(retrieved.incident_id, "INC-TEST-001")

    # 10. Test Approval Expiration
    def test_10_approval_expiration(self):
        req = self.approvals.request_approval(
            incident_id="INC-EXP-001",
            requested_action="DEPLOY_STAGING",
            required_level=4,
            current_level=2,
            timeout_seconds=0.01,
        )
        time.sleep(0.05)
        self.assertTrue(req.is_expired())

        with self.assertRaises(ApprovalSecurityError):
            self.approvals.grant_approval(
                approval_id=req.approval_id,
                approval_token=req.approval_token,
                approver="admin@internal",
            )

    # 11. Test Approval Rejection
    def test_11_approval_rejection(self):
        req = self.approvals.request_approval(
            incident_id="INC-REJ-001",
            requested_action="RESTART_CONTAINER",
            required_level=2,
            current_level=1,
        )
        rejected = self.approvals.reject_approval(
            approval_id=req.approval_id,
            approver="lead_architect@dimitri",
            decision_reason="Maintenance window active; abort restart.",
        )
        self.assertEqual(rejected.status, ApprovalStatus.REJECTED)
        self.assertEqual(rejected.approver, "lead_architect@dimitri")
        self.assertFalse(self.approvals.is_action_approved("INC-REJ-001", "RESTART_CONTAINER"))

    # 12. Test Approval Authorization (Valid Token)
    def test_12_approval_authorization(self):
        req = self.approvals.request_approval(
            incident_id="INC-AUTH-001",
            requested_action="DEPLOY_STAGING",
            required_level=4,
            current_level=2,
        )
        approved = self.approvals.grant_approval(
            approval_id=req.approval_id,
            approval_token=req.approval_token,
            approver="admin@internal",
            decision_reason="Staging verified by architect.",
        )
        self.assertEqual(approved.status, ApprovalStatus.APPROVED)
        self.assertTrue(self.approvals.is_action_approved("INC-AUTH-001", "DEPLOY_STAGING"))

    # 13. Test Duplicate Approval Replay Prevention
    def test_13_duplicate_approval(self):
        req = self.approvals.request_approval(
            incident_id="INC-DUP-001",
            requested_action="DEPLOY_STAGING",
            required_level=4,
            current_level=2,
        )
        self.approvals.grant_approval(
            approval_id=req.approval_id,
            approval_token=req.approval_token,
            approver="admin@internal",
        )
        with self.assertRaises(ApprovalSecurityError):
            self.approvals.grant_approval(
                approval_id=req.approval_id,
                approval_token=req.approval_token,
                approver="another_admin@internal",
            )

    # 14. Test Notification Dry Run Mode
    def test_14_notification_dry_run(self):
        rec = self.notifier.notify(
            incident_id="INC-NOTIF-001",
            event_type=NotificationEventType.INCIDENT_DETECTED,
            severity=NotificationSeverity.WARNING,
            service="test-app",
            description="High latency detected on healthcheck",
        )
        self.assertEqual(rec.status, NotificationDeliveryStatus.DRY_RUN)
        self.assertIn("INC-NOTIF-001", rec.subject)
        self.assertIn("High latency detected", rec.body)

    # 15. Test Email Formatting
    def test_15_email_formatting(self):
        subj = self.notifier.format_subject(
            NotificationSeverity.ERROR, "INC-FORMAT-001", NotificationEventType.STAGING_FAILED
        )
        self.assertEqual(subj, "[Dimitri][ERROR] Incident INC-FORMAT-001 — Staging Failed")

        body = self.notifier.format_body(
            incident_id="INC-FORMAT-001",
            service="test-app",
            event_type=NotificationEventType.STAGING_FAILED,
            severity=NotificationSeverity.ERROR,
            description="Candidate container crashed on health probe.",
            details={"candidate_image": "dimitri-app:repair-1234", "probe": 1},
        )
        self.assertIn("DIMITRI SELF-HEALING SERVER ALERT", body)
        self.assertIn("Incident ID:    INC-FORMAT-001", body)
        self.assertIn("candidate_image: dimitri-app:repair-1234", body)

    # 16. Test Secret Sanitization
    def test_16_secret_sanitization(self):
        dirty_text = (
            "Exception during DB connect: postgres://dbuser:super_secret_password_123@db.prod:5432/main\n"
            "AWS Key: AKIAIOSFODNN7EXAMPLE\n"
            "Bearer eyJhbGciOiJIUzI1NiIsInR5cCI6IkpXVCJ9.token_payload_secret\n"
            "api_key = secret_api_key_value_abcdef123456"
        )
        cleaned = NotificationSanitizer.sanitize(dirty_text)
        self.assertNotIn("super_secret_password_123", cleaned)
        self.assertNotIn("AKIAIOSFODNN7EXAMPLE", cleaned)
        self.assertNotIn("token_payload_secret", cleaned)
        self.assertIn("[REDACTED_PASSWORD]", cleaned)
        self.assertIn("[REDACTED_AWS_KEY]", cleaned)
        self.assertIn("[REDACTED_BEARER_TOKEN]", cleaned)

    # 17. Test Notification Deduplication & Cooldown Throttling
    def test_17_notification_deduplication(self):
        n1 = self.notifier.notify(
            incident_id="INC-STORM-001",
            event_type=NotificationEventType.INCIDENT_DETECTED,
            severity=NotificationSeverity.WARNING,
            service="test-app",
            description="First crash alert",
        )
        self.assertEqual(n1.status, NotificationDeliveryStatus.DRY_RUN)

        # Immediate second notification with same key should be throttled
        n2 = self.notifier.notify(
            incident_id="INC-STORM-001",
            event_type=NotificationEventType.INCIDENT_DETECTED,
            severity=NotificationSeverity.WARNING,
            service="test-app",
            description="Duplicate crash alert within cooldown",
        )
        self.assertEqual(n2.status, NotificationDeliveryStatus.THROTTLED)

    # 18. Test Notification Retry on SMTP Failure
    @patch("smtplib.SMTP")
    def test_18_notification_retry(self, mock_smtp_cls):
        mock_smtp = MagicMock()
        mock_smtp.__enter__.return_value = mock_smtp
        mock_smtp.send_message.side_effect = [
            smtplib.SMTPException("Transient network timeout"),
            None,  # Succeeds on 2nd attempt
        ]
        mock_smtp_cls.return_value = mock_smtp

        smtp_notifier = EmailNotifier(
            smtp_host="mail.example.com",
            smtp_port=587,
            dry_run=False,
            max_retries=3,
        )
        rec = smtp_notifier.notify(
            incident_id="INC-RETRY-001",
            event_type=NotificationEventType.INFRASTRUCTURE_RECOVERY_STARTED,
            severity=NotificationSeverity.INFO,
            service="test-app",
            description="Testing retry logic",
        )
        self.assertEqual(rec.status, NotificationDeliveryStatus.SENT)
        self.assertEqual(rec.attempt_count, 2)

    # 19. Test Unrecoverable SMTP Failure
    @patch("smtplib.SMTP")
    def test_19_smtp_failure(self, mock_smtp_cls):
        mock_smtp = MagicMock()
        mock_smtp.__enter__.return_value = mock_smtp
        mock_smtp.send_message.side_effect = smtplib.SMTPException("Mail server down")
        mock_smtp_cls.return_value = mock_smtp

        smtp_notifier = EmailNotifier(
            smtp_host="mail.example.com",
            smtp_port=587,
            dry_run=False,
            max_retries=2,
        )
        rec = smtp_notifier.notify(
            incident_id="INC-FAIL-001",
            event_type=NotificationEventType.INFRASTRUCTURE_RECOVERY_FAILED,
            severity=NotificationSeverity.ERROR,
            service="test-app",
            description="Testing complete failure",
        )
        self.assertEqual(rec.status, NotificationDeliveryStatus.FAILED)
        self.assertEqual(rec.attempt_count, 2)
        self.assertIn("Mail server down", rec.error_message)

    # 20. Test Critical Escalation Notification
    def test_20_critical_escalation(self):
        rec = self.notifier.notify(
            incident_id="INC-CRIT-001",
            event_type=NotificationEventType.CRITICAL_ESCALATION,
            severity=NotificationSeverity.CRITICAL,
            service="test-app",
            description="Rollback failed to deploy known-good image.",
        )
        self.assertEqual(rec.severity, NotificationSeverity.CRITICAL)
        self.assertIn("Immediate human intervention is required", rec.body)

    # 21. Test Production Deployment Rejection
    def test_21_production_deployment_rejection(self):
        policy = AutonomyPolicyEngine(current_level=2)
        dec = policy.evaluate_action(AutonomyAction.DEPLOY_PRODUCTION)
        self.assertEqual(dec.decision, PolicyDecisionStatus.FORBIDDEN)
        self.assertIn(dec.reason, ["PRODUCTION_DEPLOYMENT_NOT_AVAILABLE", "PRODUCTION_DEPLOYMENT_NOT_ALLOWED"])


if __name__ == "__main__":
    unittest.main()
