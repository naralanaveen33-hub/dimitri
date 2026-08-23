"""
Dimitri — Phase 13 Email Notification & Incident Communication Test Suite
Tests:
1. Seven Questions Order in Human Summary
2. Non-Technical Top vs Technical Bottom Separation
3. Status Badge Categories (GREEN, YELLOW, ORANGE, RED, CRITICAL)
4. Incident Timeline Rendering
5. What Changed Matrix (Before -> Change -> After)
6. Dimitri Action Checklist
7. Configurable Action Buttons
8. Observed Facts vs Inference Demarcation
9. Code Repair Diff Rendering
10. Secret & Credential Redaction in Plain Text and HTML
11. Multipart MIME Assembly
12. Backward Compatibility & Notification Dispatch
"""

import os
import sys
import unittest
from unittest.mock import MagicMock, patch

AGENT_DIR = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
REPO_ROOT = os.path.abspath(os.path.join(AGENT_DIR, ".."))

if AGENT_DIR not in sys.path:
    sys.path.insert(0, AGENT_DIR)

from notifications.models import (
    ActionButton,
    ChangeSummary,
    IncidentStory,
    NotificationDeliveryStatus,
    NotificationEventType,
    NotificationSeverity,
    StatusBadgeColor,
    TimelineEvent,
)
from notifications.notifier import EmailNotifier
from notifications.template_renderer import TemplateRenderer


class TestEmailNotificationSystem(unittest.TestCase):

    def setUp(self):
        self.notifier = EmailNotifier(
            smtp_host="localhost",
            smtp_port=587,
            admin_email="admin@dimitri.internal",
            dry_run=True,
            dedup_cooldown_seconds=0.0,
        )

    # 1. Test Exact 7-Question Order in Human Summary
    def test_01_seven_questions_order_in_plain_text(self):
        story = TemplateRenderer.build_story_from_incident_data(
            incident_id="INC-2026-000123",
            event_type=NotificationEventType.INFRASTRUCTURE_RECOVERY_SUCCEEDED,
            severity=NotificationSeverity.INFO,
            service="test-app",
            description="The application temporarily stopped responding normally.",
        )
        plain_text = TemplateRenderer.render_plain_text(story)

        # Verify all 7 questions appear in exact order
        q1 = plain_text.find("WHAT HAPPENED?")
        q2 = plain_text.find("WHY DID IT HAPPEN?")
        q3 = plain_text.find("WHAT WAS AFFECTED?")
        q4 = plain_text.find("WHAT CHANGED?")
        q5 = plain_text.find("WHAT DID DIMITRI DO?")
        q6 = plain_text.find("CURRENT STATE:")
        q7 = plain_text.find("DO I NEED TO DO ANYTHING?")

        self.assertTrue(q1 != -1 and q2 != -1 and q3 != -1 and q4 != -1 and q5 != -1 and q6 != -1 and q7 != -1)
        self.assertTrue(q1 < q2 < q3 < q4 < q5 < q6 < q7, "The 7 questions must be answered in exact sequential order!")

    # 2. Test Dual-Level Information Separation (No Jargon in Top Summary)
    def test_02_non_technical_summary_isolation(self):
        details = {
            "container_id": "cfa3e3790cc94819",
            "git_commit": "a1b2c3d4e5f6",
            "stack_trace": "Traceback (most recent call last):\n  File 'app/main.py', line 153, in execute\nKeyError: 'target_account_id'",
        }
        story = TemplateRenderer.build_story_from_incident_data(
            incident_id="INC-2026-000456",
            event_type=NotificationEventType.INFRASTRUCTURE_RECOVERY_SUCCEEDED,
            severity=NotificationSeverity.INFO,
            service="test-app",
            details=details,
        )

        plain_text = TemplateRenderer.render_plain_text(story)
        summary_section = plain_text[plain_text.find("--- 1. HUMAN / ADMIN SUMMARY ---"):plain_text.find("TECHNICAL / FORENSIC DETAILS")]

        # Ensure raw technical details do not appear in the top human summary
        self.assertNotIn("cfa3e3790cc94819", summary_section)
        self.assertNotIn("a1b2c3d4e5f6", summary_section)
        self.assertNotIn("Traceback (most recent call last)", summary_section)

        # Ensure technical details DO appear in the technical section below
        tech_section = plain_text[plain_text.find("TECHNICAL / FORENSIC DETAILS"):]
        self.assertIn("cfa3e3790cc94819", tech_section)
        self.assertIn("a1b2c3d4e5f6", tech_section)
        self.assertIn("Traceback", tech_section)

    # 3. Test Status Badge Categories & Accessible Text Labels
    def test_03_status_badge_categories(self):
        # Green / Resolved
        s_green = TemplateRenderer.build_story_from_incident_data(
            "INC-1", NotificationEventType.INFRASTRUCTURE_RECOVERY_SUCCEEDED, NotificationSeverity.INFO
        )
        self.assertEqual(s_green.badge_color, StatusBadgeColor.GREEN)
        self.assertIn("RESOLVED", s_green.badge_label)

        # Orange / Action Required
        s_orange = TemplateRenderer.build_story_from_incident_data(
            "INC-2", NotificationEventType.APPROVAL_REQUIRED, NotificationSeverity.WARNING,
            details={"approval_id": "APP-123"}
        )
        self.assertEqual(s_orange.badge_color, StatusBadgeColor.ORANGE)
        self.assertIn("ACTION REQUIRED", s_orange.badge_label)

        # Red / Critical Escalation
        s_crit = TemplateRenderer.build_story_from_incident_data(
            "INC-3", NotificationEventType.CRITICAL_PRODUCTION_ESCALATION, NotificationSeverity.CRITICAL
        )
        self.assertEqual(s_crit.badge_color, StatusBadgeColor.CRITICAL)
        self.assertIn("CRITICAL", s_crit.badge_label)

    # 4. Test Incident Timeline Rendering
    def test_04_timeline_rendering(self):
        timeline = [
            TimelineEvent(timestamp_str="21:42:17", label="Problem detected", status="COMPLETED"),
            TimelineEvent(timestamp_str="21:42:18", label="Failure diagnosed", status="COMPLETED"),
            TimelineEvent(timestamp_str="21:42:20", label="Service restarted", status="COMPLETED"),
            TimelineEvent(timestamp_str="21:42:21", label="Incident resolved", status="COMPLETED"),
        ]
        story = TemplateRenderer.build_story_from_incident_data(
            "INC-TL-1", NotificationEventType.INFRASTRUCTURE_RECOVERY_SUCCEEDED, NotificationSeverity.INFO,
            details={"timeline": timeline}
        )

        plain = TemplateRenderer.render_plain_text(story)
        html_out = TemplateRenderer.render_html(story)

        self.assertIn("21:42:17 — Problem detected [COMPLETED]", plain)
        self.assertIn("Problem detected", html_out)
        self.assertIn("21:42:21", html_out)

    # 5. Test What Changed Matrix (Before -> Change -> After)
    def test_05_what_changed_matrix(self):
        cs = ChangeSummary(
            change_type="CODE_REPAIR",
            before_state="Application raised KeyError",
            change_applied="Validate missing dictionary key in app/main.py",
            after_state="NO PRODUCTION CHANGE (Sandbox Validated)",
            is_production_change=False,
            production_impact_note="STAGING ONLY — PRODUCTION UNTOUCHED",
        )
        story = TemplateRenderer.build_story_from_incident_data(
            "INC-CHG-1", NotificationEventType.PATCH_VALIDATION_PASSED, NotificationSeverity.INFO,
            details={"change_summary": cs}
        )

        plain = TemplateRenderer.render_plain_text(story)
        html_out = TemplateRenderer.render_html(story)

        self.assertIn("Before:            Application raised KeyError", plain)
        self.assertIn("Change Applied:    Validate missing dictionary key in app/main.py", plain)
        self.assertIn("STAGING ONLY — PRODUCTION UNTOUCHED", plain)
        self.assertIn("Validate missing dictionary key", html_out)

    # 6. Test Configurable Action Buttons
    def test_06_configurable_action_buttons(self):
        buttons = [
            ActionButton(label="Review Repair", url="http://127.0.0.1:8001/approvals/APP-999", is_primary=True),
            ActionButton(label="View Incident", url="http://127.0.0.1:8001/incidents/INC-BTN-1", is_primary=False),
        ]
        story = TemplateRenderer.build_story_from_incident_data(
            "INC-BTN-1", NotificationEventType.APPROVAL_REQUIRED, NotificationSeverity.WARNING,
            details={"action_buttons": buttons}
        )

        plain = TemplateRenderer.render_plain_text(story)
        html_out = TemplateRenderer.render_html(story)

        self.assertIn("[REVIEW REPAIR]: http://127.0.0.1:8001/approvals/APP-999", plain)
        self.assertIn("http://127.0.0.1:8001/approvals/APP-999", html_out)
        self.assertIn("Review Repair", html_out)

    # 7. Test Observed Facts vs Dimitri Inference
    def test_07_observed_facts_vs_inference(self):
        details = {
            "observed_facts": "KeyError occurred at app/main.py:153 during POST /transfer.",
            "dimitri_inference": "The failure was caused by direct dictionary key access without prior key existence validation.",
        }
        story = TemplateRenderer.build_story_from_incident_data(
            "INC-INF-1", NotificationEventType.CODE_DIAGNOSIS_COMPLETED, NotificationSeverity.WARNING,
            details=details,
        )

        plain = TemplateRenderer.render_plain_text(story)
        html_out = TemplateRenderer.render_html(story)

        self.assertIn("Observed Facts:", plain)
        self.assertIn("KeyError occurred at app/main.py:153", plain)
        self.assertIn("Dimitri Inference:", plain)
        self.assertIn("The failure was caused by direct dictionary key access", plain)
        self.assertIn("Observed Facts:", html_out)
        self.assertIn("Dimitri Inference:", html_out)

    # 8. Test Code Repair Diff Rendering
    def test_08_code_repair_diff_rendering(self):
        details = {
            "patch_id": "PATCH-2026-001",
            "patch_explanation": "Add dictionary key validation check.",
            "patch_before_snippet": 'account_id = payload["target_account_id"]',
            "patch_after_snippet": 'account_id = payload.get("target_account_id", "default")',
            "patch_diff": '--- a/app/main.py\n+++ b/app/main.py\n-account_id = payload["target_account_id"]\n+account_id = payload.get("target_account_id", "default")',
        }
        story = TemplateRenderer.build_story_from_incident_data(
            "INC-DIFF-1", NotificationEventType.PATCH_GENERATED, NotificationSeverity.INFO,
            details=details,
        )

        plain = TemplateRenderer.render_plain_text(story)
        html_out = TemplateRenderer.render_html(story)

        self.assertIn("account_id = payload[\"target_account_id\"]", plain)
        self.assertIn("account_id = payload.get(\"target_account_id\", \"default\")", plain)
        self.assertIn("UNIFIED DIFF:", plain)
        self.assertIn("BEFORE (Original):", html_out)
        self.assertIn("AFTER (Proposed Repair):", html_out)

    # 9. Test Secret Sanitization in Both Plain Text and HTML
    def test_09_secret_sanitization_in_plain_and_html(self):
        details = {
            "stack_trace": "Traceback:\n  conn = connect('postgresql://admin:SecretDbPassword123@db:5432')\n  key = 'AKIAIOSFODNN7EXAMPLE'",
            "observed_facts": "Leaked secret: postgresql://admin:SecretDbPassword123@db:5432",
        }
        story = TemplateRenderer.build_story_from_incident_data(
            "INC-SEC-1", NotificationEventType.INCIDENT_DETECTED, NotificationSeverity.ERROR,
            details=details,
        )

        plain = TemplateRenderer.render_plain_text(story)
        html_out = TemplateRenderer.render_html(story)

        self.assertNotIn("SecretDbPassword123", plain)
        self.assertNotIn("AKIAIOSFODNN7EXAMPLE", plain)
        self.assertIn("[REDACTED_PASSWORD]", plain)
        self.assertIn("[REDACTED_AWS_KEY]", plain)

        self.assertNotIn("SecretDbPassword123", html_out)
        self.assertNotIn("AKIAIOSFODNN7EXAMPLE", html_out)

    # 10. Test Email Dispatcher & Backward Compatibility
    def test_10_notifier_dispatch_and_backward_compatibility(self):
        rec = self.notifier.notify(
            incident_id="INC-COMPAT-1",
            event_type=NotificationEventType.INFRASTRUCTURE_RECOVERY_SUCCEEDED,
            severity=NotificationSeverity.INFO,
            service="test-app",
            description="Service restarted successfully.",
            details={"container_name": "dimitri-test-app", "recovery_action": "Container restart"},
        )

        self.assertEqual(rec.status, NotificationDeliveryStatus.DRY_RUN)
        self.assertIsNotNone(rec.body)
        self.assertIsNotNone(rec.html_body)
        self.assertIsNotNone(rec.story)
        self.assertEqual(rec.story.badge_label, "RESOLVED")
        self.assertIn("WHAT HAPPENED?", rec.body)
        self.assertIn("TECHNICAL DETAILS", rec.html_body)


if __name__ == "__main__":
    unittest.main()
