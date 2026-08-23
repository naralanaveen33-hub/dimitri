"""
Dimitri — Self-Healing Server (Phase 13)
Production Email Template Renderer & Dual-Level Incident Story Builder
"""

import html
import time
from typing import Dict, List, Optional
from notifications.models import (
    ActionButton,
    ChangeSummary,
    IncidentStory,
    NotificationEventType,
    NotificationSeverity,
    StatusBadgeColor,
    TimelineEvent,
)
from notifications.sanitizer import NotificationSanitizer

# Color Theme Definitions for Badges & Accents
BADGE_COLORS = {
    StatusBadgeColor.GREEN: {
        "bg": "#ECFDF5",
        "border": "#10B981",
        "text": "#065F46",
        "pill": "#10B981",
    },
    StatusBadgeColor.YELLOW: {
        "bg": "#FFFBEB",
        "border": "#F59E0B",
        "text": "#92400E",
        "pill": "#F59E0B",
    },
    StatusBadgeColor.ORANGE: {
        "bg": "#FFF7ED",
        "border": "#F97316",
        "text": "#9A3412",
        "pill": "#F97316",
    },
    StatusBadgeColor.RED: {
        "bg": "#FEF2F2",
        "border": "#EF4444",
        "text": "#991B1B",
        "pill": "#EF4444",
    },
    StatusBadgeColor.CRITICAL: {
        "bg": "#450A0A",
        "border": "#DC2626",
        "text": "#FEE2E2",
        "pill": "#DC2626",
    },
}


class TemplateRenderer:
    """Renders dual-level (Non-Technical Summary + Technical Forensic) responsive emails."""

    @classmethod
    def build_story_from_incident_data(
        cls,
        incident_id: str,
        event_type: NotificationEventType,
        severity: NotificationSeverity,
        service: str = "test-app",
        environment: str = "Production",
        description: str = "",
        details: Optional[Dict] = None,
    ) -> IncidentStory:
        """Constructs an IncidentStory populated with structured facts."""
        details = details or {}

        # Default Badge and Title mappings
        badge_color = StatusBadgeColor.GREEN
        badge_label = "RESOLVED"
        title = "Your application is healthy again"
        what_happened = description or "The application temporarily encountered an anomaly."
        why_it_happened = "Dimitri detected that the application required operational intervention."
        what_was_affected = f"The {service} service in {environment} was temporarily degraded."
        what_changed = "Dimitri applied automated recovery and verified system stability."
        current_state = "GREEN — Application is operational and healthy."
        action_req = "No action is currently required. Dimitri will continue monitoring the application."
        is_action_required = False

        dimitri_actions = [
            "Detected the anomaly",
            "Evaluated system telemetry",
            "Executed automated recovery",
            "Verified operational health",
        ]
        actions_completed = ["Detected", "Diagnosed", "Recovered", "Verified"]

        timeline = [
            TimelineEvent(timestamp_str="00:00:00", label="Problem detected", status="COMPLETED"),
            TimelineEvent(timestamp_str="00:00:01", label="Recovery executed", status="COMPLETED"),
            TimelineEvent(timestamp_str="00:00:03", label="Health verified", status="COMPLETED"),
            TimelineEvent(timestamp_str="00:00:03", label="Incident resolved", status="COMPLETED"),
        ]

        change_summary = ChangeSummary(
            change_type="INFRASTRUCTURE",
            before_state="Application Unhealthy (HTTP 503)",
            change_applied="Container Restarted via Recovery Helper",
            after_state="Application Healthy (HTTP 200)",
            is_production_change=False,
            production_impact_note="NO CODE CHANGE APPLIED TO PRODUCTION",
        )

        buttons = [
            ActionButton(label="View Dashboard", url=details.get("dashboard_url", "http://127.0.0.1:3000"), is_primary=False),
            ActionButton(label="View Incident", url=details.get("incident_url", f"http://127.0.0.1:8001/incidents/{incident_id}"), is_primary=True),
        ]

        # Context-specific event overrides
        if event_type in (NotificationEventType.INFRASTRUCTURE_RECOVERY_SUCCEEDED,):
            badge_label = "RESOLVED"
            badge_color = StatusBadgeColor.GREEN
            title = "Your application is healthy again"
            what_happened = "The application temporarily stopped responding normally."
            why_it_happened = "Dimitri detected that the application had entered an unhealthy state."
            what_was_affected = f"The {environment.lower()} application was temporarily unavailable."
            what_changed = "Dimitri restarted the affected application container."
            dimitri_actions = [
                "Detected the problem",
                "Diagnosed the failure",
                "Applied an authorized recovery action",
                "Verified the application",
                "Confirmed stability",
            ]
            current_state = "GREEN — Application is healthy."
            actions_completed = ["Detected", "Diagnosed", "Restarted", "Verified"]

        elif event_type in (NotificationEventType.APPROVAL_REQUIRED,):
            badge_label = "ACTION REQUIRED"
            badge_color = StatusBadgeColor.ORANGE
            title = "Administrator Approval Required for Code Repair"
            what_happened = "Dimitri formulated and validated a code repair for a detected exception."
            why_it_happened = "A diagnosed code failure requires human approval before proceeding to production."
            what_was_affected = f"The {service} application encountered an unhandled exception."
            what_changed = "Repair patch validated in isolated sandbox; awaiting manual authorization."
            current_state = "YELLOW — Production is running existing version; patch is pending approval."
            action_req = "Administrator approval is required before the proposed repair can be deployed."
            is_action_required = True
            change_summary = ChangeSummary(
                change_type="CODE_REPAIR",
                before_state=f"Application raised {details.get('exception_type', 'Exception')}",
                change_applied=f"Proposed patch {details.get('patch_id', 'PATCH-001')}",
                after_state="Pending Approval (No Production Change)",
                is_production_change=False,
                production_impact_note="NO PRODUCTION CHANGE YET",
            )
            buttons = [
                ActionButton(label="Review Repair", url=details.get("approval_url", f"http://127.0.0.1:8001/approvals/{details.get('approval_id', '')}"), is_primary=True),
                ActionButton(label="View Incident", url=details.get("incident_url", f"http://127.0.0.1:8001/incidents/{incident_id}"), is_primary=False),
            ]

        elif event_type in (NotificationEventType.PRODUCTION_ROLLBACK_SUCCEEDED, NotificationEventType.STAGING_ROLLBACK_SUCCEEDED):
            badge_label = "ROLLBACK SUCCESSFUL"
            badge_color = StatusBadgeColor.GREEN
            title = "Automatic Rollback Completed Successfully"
            what_happened = "A candidate deployment encountered a validation or health issue and was rolled back."
            why_it_happened = "Dimitri's post-deployment monitor detected an anomaly and triggered automatic recovery."
            what_was_affected = f"The candidate deployment in {environment} was halted."
            what_changed = "The previous known-good image version was restored."
            current_state = "GREEN — Known-good version restored and operational."
            action_req = "No immediate action required. Review the failed candidate diagnostic dossier."
            change_summary = ChangeSummary(
                change_type="ROLLBACK",
                before_state="Candidate Image Failed Validation",
                change_applied=f"Restored Known-Good Image {details.get('restored_image', 'known-good')}",
                after_state="Restored Version Operational (HTTP 200)",
                is_production_change=True,
                production_impact_note="RESTORED KNOWN-GOOD REVISION",
            )
            buttons = [
                ActionButton(label="View Failed Deployment", url=details.get("deployment_url", f"http://127.0.0.1:8001/deployments/{incident_id}"), is_primary=True),
                ActionButton(label="View Incident", url=details.get("incident_url", f"http://127.0.0.1:8001/incidents/{incident_id}"), is_primary=False),
            ]

        elif event_type in (NotificationEventType.CRITICAL_PRODUCTION_ESCALATION, NotificationEventType.CRITICAL_ESCALATION):
            badge_label = "CRITICAL"
            badge_color = StatusBadgeColor.CRITICAL
            title = "Critical Production Escalation — Manual Intervention Required"
            what_happened = "An automated recovery or rollback attempt encountered an unrecoverable condition."
            why_it_happened = details.get("trigger_reason", "Automated recovery halted to prevent infinite restart loops.")
            what_was_affected = f"The {service} production container requires immediate human review."
            what_changed = "Automation halted safely; administrator notification escalated."
            current_state = "RED — Manual engineer intervention required."
            action_req = "Immediate human intervention is required to investigate container or host state."
            is_action_required = True
            buttons = [
                ActionButton(label="Investigate Incident", url=details.get("incident_url", f"http://127.0.0.1:8001/incidents/{incident_id}"), is_primary=True),
                ActionButton(label="Open Dashboard", url=details.get("dashboard_url", "http://127.0.0.1:3000"), is_primary=False),
            ]

        elif event_type in (NotificationEventType.PRODUCTION_DEPLOYMENT_SUCCEEDED,):
            badge_label = "DEPLOYMENT SUCCESSFUL"
            badge_color = StatusBadgeColor.GREEN
            title = "Production Deployment Validated & Operational"
            what_happened = "A repaired application release was deployed to production and passed canary validation."
            why_it_happened = "All 5 production safety gates and post-deployment stability monitoring passed."
            what_was_affected = f"Production {service} updated to repaired version."
            what_changed = f"Promoted candidate {details.get('candidate_image', '')} to live production."
            current_state = "GREEN — Repaired application is healthy and serving live requests."

        return IncidentStory(
            application_name=details.get("application_name", "Dimitri Test Application"),
            environment=environment,
            incident_id=incident_id,
            severity=severity,
            event_type=event_type,
            badge_label=badge_label,
            badge_color=badge_color,
            incident_title=title,
            what_happened=what_happened,
            why_it_happened=why_it_happened,
            what_was_affected=what_was_affected,
            what_changed=what_changed,
            dimitri_actions=dimitri_actions,
            current_state=current_state,
            action_required=action_req,
            is_action_required=is_action_required,
            timeline=details.get("timeline", timeline),
            change_summary=details.get("change_summary", change_summary),
            actions_completed=details.get("actions_completed", actions_completed),
            action_buttons=details.get("action_buttons", buttons),
            detection_method=details.get("detection_method", "Health Probe / Telemetry"),
            service_name=service,
            exception_type=details.get("exception_type"),
            exception_message=details.get("exception_message"),
            http_method=details.get("http_method"),
            http_endpoint=details.get("http_endpoint"),
            http_status_code=details.get("http_status_code"),
            source_file=details.get("source_file"),
            source_line=details.get("source_line"),
            source_function=details.get("source_function"),
            observed_facts=details.get("observed_facts"),
            dimitri_inference=details.get("dimitri_inference"),
            confidence_score=details.get("confidence_score"),
            confidence_category=details.get("confidence_category"),
            root_cause_analysis=details.get("root_cause_analysis"),
            recovery_action=details.get("recovery_action"),
            recovery_attempts=details.get("recovery_attempts"),
            recovery_duration_seconds=details.get("recovery_duration_seconds"),
            health_probe_results=details.get("health_probe_results"),
            stability_window=details.get("stability_window"),
            container_name=details.get("container_name"),
            container_id=details.get("container_id"),
            docker_image=details.get("docker_image"),
            image_digest=details.get("image_digest"),
            git_branch=details.get("git_branch"),
            git_commit=details.get("git_commit"),
            patch_id=details.get("patch_id"),
            approval_id=details.get("approval_id"),
            deployment_id=details.get("deployment_id"),
            rollback_id=details.get("rollback_id"),
            patch_explanation=details.get("patch_explanation"),
            patch_diff=details.get("patch_diff"),
            patch_before_snippet=details.get("patch_before_snippet"),
            patch_after_snippet=details.get("patch_after_snippet"),
            sanitized_stack_trace=details.get("stack_trace"),
            application_logs=details.get("application_logs"),
            additional_details=details,
        )

    @classmethod
    def render_plain_text(cls, story: IncidentStory) -> str:
        """Renders structured, accessible plain-text alert answering all 7 questions first."""
        s = story
        lines = [
            f"================================================================================",
            f"DIMITRI SELF-HEALING SERVER ALERT",
            f"Status: [{s.badge_label}] | Severity: {s.severity.value}",
            f"================================================================================",
            f"Incident ID:    {s.incident_id}",
            f"TITLE:       {s.incident_title}",
            f"APPLICATION: {s.application_name}",
            f"ENVIRONMENT: {s.environment}",
            f"TIMESTAMP:   {s.timestamp_str}",
            f"--------------------------------------------------------------------------------",
            f"",
            f"--- 1. HUMAN / ADMIN SUMMARY ---",
            f"",
            f"WHAT HAPPENED?",
            f"  {s.what_happened}",
            f"",
            f"WHY DID IT HAPPEN?",
            f"  {s.why_it_happened}",
            f"",
            f"WHAT WAS AFFECTED?",
            f"  {s.what_was_affected}",
            f"",
            f"WHAT CHANGED?",
            f"  {s.what_changed}",
            f"",
            f"WHAT DID DIMITRI DO?",
        ]
        for act in s.dimitri_actions:
            lines.append(f"  ✓ {act}")

        lines.extend([
            f"",
            f"CURRENT STATE:",
            f"  {s.current_state}",
            f"",
            f"DO I NEED TO DO ANYTHING?",
            f"  {s.action_required}",
            f"",
        ])

        if s.action_buttons:
            lines.append(f"ACTIONS:")
            for btn in s.action_buttons:
                lines.append(f"  [{btn.label.upper()}]: {btn.url}")
            lines.append("")

        # Section 3: Timeline
        if s.timeline:
            lines.append(f"--- 2. INCIDENT TIMELINE ---")
            for ev in s.timeline:
                lines.append(f"  {ev.timestamp_str} — {ev.label} [{ev.status}]")
            lines.append("")

        # Section 4: What Changed Matrix
        if s.change_summary:
            cs = s.change_summary
            lines.extend([
                f"--- 3. WHAT CHANGED (CHANGE MATRIX) ---",
                f"  Change Type:       {cs.change_type}",
                f"  Before:            {cs.before_state}",
                f"  Change Applied:    {cs.change_applied}",
                f"  After:             {cs.after_state}",
                f"  Production Note:   {cs.production_impact_note}",
                f"",
            ])

        # Section 5: Dimitri Actions Checklist
        if s.actions_completed:
            lines.extend([
                f"--- 4. DIMITRI COMPLETED ACTIONS ---",
                f"  " + "  ->  ".join([f"[{a}]" for a in s.actions_completed]),
                f"",
            ])

        # Section 7: Technical & Forensic Details
        lines.extend([
            f"================================================================================",
            f"TECHNICAL / FORENSIC DETAILS",
            f"================================================================================",
            f"Incident ID:         {s.incident_id}",
            f"Service Name:        {s.service_name}",
            f"Environment:         {s.environment}",
            f"Severity:            {s.severity.value}",
            f"Detection Method:    {s.detection_method or 'N/A'}",
        ])

        if s.exception_type:
            lines.extend([
                f"Exception Type:      {s.exception_type}",
                f"Exception Message:   {s.exception_message or 'N/A'}",
            ])
        if s.http_endpoint:
            lines.extend([
                f"HTTP Request:        {s.http_method or 'GET'} {s.http_endpoint} (Status: {s.http_status_code or 'N/A'})",
            ])
        if s.source_file:
            lines.extend([
                f"Source Location:     {s.source_file}:{s.source_line or 'N/A'} in {s.source_function or 'N/A'}()",
            ])
        if s.confidence_score is not None:
            lines.append(f"Confidence Score:    {s.confidence_score:.2f} ({s.confidence_category or 'N/A'})")
        if s.root_cause_analysis:
            lines.append(f"Root Cause Analysis: {s.root_cause_analysis}")
        if s.recovery_action:
            lines.extend([
                f"Recovery Action:     {s.recovery_action}",
                f"Recovery Duration:   {s.recovery_duration_seconds or 0.0:.2f}s",
            ])
        if s.container_name or s.container_id:
            lines.extend([
                f"Container Name:      {s.container_name or 'N/A'}",
                f"Container ID:        {s.container_id or 'N/A'}",
                f"Docker Image:        {s.docker_image or 'N/A'}",
                f"Image Digest:        {s.image_digest or 'N/A'}",
            ])
        if s.git_commit:
            lines.extend([
                f"Git Branch:          {s.git_branch or 'main'}",
                f"Git Commit:          {s.git_commit}",
            ])
        if s.patch_id:
            lines.append(f"Patch ID:            {s.patch_id}")
        if s.approval_id:
            lines.append(f"Approval ID:         {s.approval_id}")
        if s.deployment_id:
            lines.append(f"Deployment ID:       {s.deployment_id}")
        if s.rollback_id:
            lines.append(f"Rollback ID:         {s.rollback_id}")

        if s.additional_details:
            lines.append("Additional Context:")
            for k, v in s.additional_details.items():
                if k not in ("timeline", "change_summary", "action_buttons", "stack_trace", "application_logs"):
                    lines.append(f"  • {k}: {v}")
        if s.observed_facts or s.dimitri_inference:
            lines.extend([
                f"",
                f"--- 5. OBSERVED FACTS VS DIMITRI INFERENCE ---",
                f"Observed Facts:",
                f"  {s.observed_facts or 'N/A'}",
                f"",
                f"Dimitri Inference:",
                f"  {s.dimitri_inference or 'N/A'}",
            ])

        # Section 9: Patch & Code Changes
        if s.patch_diff or s.patch_before_snippet:
            lines.extend([
                f"",
                f"--- 6. CODE REPAIR PROPOSAL / DIFF ---",
            ])
            if s.patch_explanation:
                lines.append(f"Explanation: {s.patch_explanation}\n")
            if s.patch_before_snippet:
                lines.extend([
                    f"BEFORE:",
                    f"  {s.patch_before_snippet}",
                    f"",
                    f"AFTER / PROPOSED:",
                    f"  {s.patch_after_snippet}",
                    f"",
                ])
            if s.patch_diff:
                lines.extend([
                    f"UNIFIED DIFF:",
                    f"{s.patch_diff}",
                ])

        # Section 10: Stack Trace & Logs
        if s.sanitized_stack_trace:
            lines.extend([
                f"",
                f"--- 7. FORENSIC STACK TRACE (SANITIZED) ---",
                f"{s.sanitized_stack_trace}",
            ])

        raw_text = "\n".join(lines)
        return NotificationSanitizer.sanitize(raw_text)

    @classmethod
    def render_html(cls, story: IncidentStory) -> str:
        """Renders rich, responsive HTML email with modern DevOps aesthetic."""
        s = story
        color_theme = BADGE_COLORS.get(s.badge_color, BADGE_COLORS[StatusBadgeColor.GREEN])

        # Render action buttons
        buttons_html = ""
        for btn in s.action_buttons:
            bg = "#2563EB" if btn.is_primary else "#4B5563"
            buttons_html += f"""
            <a href="{html.escape(btn.url)}" style="display:inline-block; padding:10px 18px; margin-right:10px; margin-bottom:8px; font-family:-apple-system,BlinkMacSystemFont,'Segoe UI',Roboto,Helvetica,Arial,sans-serif; font-size:14px; font-weight:600; color:#FFFFFF; background-color:{bg}; text-decoration:none; border-radius:6px; text-align:center;">
                {html.escape(btn.label)}
            </a>
            """

        # Render timeline
        timeline_html = ""
        if s.timeline:
            timeline_items = ""
            for idx, ev in enumerate(s.timeline):
                is_last = (idx == len(s.timeline) - 1)
                circle_color = "#10B981" if ev.status == "COMPLETED" else "#6B7280"
                line_html = "" if is_last else f"""<div style="width:2px; height:20px; background-color:#E5E7EB; margin-left:7px;"></div>"""
                timeline_items += f"""
                <div style="display:flex; align-items:flex-start; margin-bottom:4px;">
                    <div style="margin-right:12px; text-align:center;">
                        <div style="width:16px; height:16px; border-radius:50%; background-color:{circle_color}; margin-top:2px;"></div>
                        {line_html}
                    </div>
                    <div style="flex:1;">
                        <span style="font-size:12px; color:#6B7280; font-weight:500;">{html.escape(ev.timestamp_str)}</span> — 
                        <span style="font-size:13px; color:#1F2937; font-weight:600;">{html.escape(ev.label)}</span>
                        <span style="font-size:11px; padding:2px 6px; background-color:#F3F4F6; color:#4B5563; border-radius:4px; margin-left:6px;">{html.escape(ev.status)}</span>
                    </div>
                </div>
                """
            timeline_html = f"""
            <div style="background-color:#FFFFFF; border:1px solid #E5E7EB; border-radius:8px; padding:16px; margin-bottom:20px;">
                <h4 style="margin:0 0 12px 0; font-size:14px; font-weight:700; color:#374151; text-transform:uppercase; letter-spacing:0.5px;">Incident Timeline</h4>
                {timeline_items}
            </div>
            """

        # Render Change Matrix
        change_html = ""
        if s.change_summary:
            cs = s.change_summary
            change_html = f"""
            <div style="background-color:#F9FAFB; border:1px solid #E5E7EB; border-radius:8px; padding:16px; margin-bottom:20px;">
                <div style="display:flex; justify-content:space-between; align-items:center; margin-bottom:12px;">
                    <h4 style="margin:0; font-size:14px; font-weight:700; color:#374151; text-transform:uppercase; letter-spacing:0.5px;">What Changed</h4>
                    <span style="font-size:11px; font-weight:700; padding:3px 8px; border-radius:4px; background-color:#E0E7FF; color:#3730A3;">{html.escape(cs.change_type)}</span>
                </div>
                <table style="width:100%; border-collapse:collapse; font-size:13px;">
                    <tr>
                        <td style="padding:6px 8px; font-weight:600; color:#6B7280; width:120px;">Before:</td>
                        <td style="padding:6px 8px; color:#DC2626; font-weight:500;">{html.escape(cs.before_state)}</td>
                    </tr>
                    <tr>
                        <td style="padding:6px 8px; font-weight:600; color:#6B7280;">Change Applied:</td>
                        <td style="padding:6px 8px; color:#2563EB; font-weight:600;">{html.escape(cs.change_applied)}</td>
                    </tr>
                    <tr>
                        <td style="padding:6px 8px; font-weight:600; color:#6B7280;">After:</td>
                        <td style="padding:6px 8px; color:#10B981; font-weight:600;">{html.escape(cs.after_state)}</td>
                    </tr>
                    <tr>
                        <td style="padding:6px 8px; font-weight:600; color:#6B7280;">Production Note:</td>
                        <td style="padding:6px 8px; color:#4B5563; font-style:italic;">{html.escape(cs.production_impact_note)}</td>
                    </tr>
                </table>
            </div>
            """

        # Render Actions Checklist
        dimitri_actions_html = "".join([
            f"""<li style="margin-bottom:6px; color:#1F2937; font-size:14px;"><strong>✓</strong> {html.escape(act)}</li>"""
            for act in s.dimitri_actions
        ])

        # Render Technical Details Rows
        tech_rows = f"""
        <tr><td style="padding:6px 8px; font-weight:600; color:#6B7280;">Incident ID</td><td style="padding:6px 8px; font-family:monospace; color:#1F2937;">{html.escape(s.incident_id)}</td></tr>
        <tr><td style="padding:6px 8px; font-weight:600; color:#6B7280;">Service</td><td style="padding:6px 8px; color:#1F2937;">{html.escape(s.service_name)} ({html.escape(s.environment)})</td></tr>
        <tr><td style="padding:6px 8px; font-weight:600; color:#6B7280;">Severity</td><td style="padding:6px 8px; color:#1F2937;">{html.escape(s.severity.value)}</td></tr>
        <tr><td style="padding:6px 8px; font-weight:600; color:#6B7280;">Detection Method</td><td style="padding:6px 8px; color:#1F2937;">{html.escape(s.detection_method or 'Health Probe')}</td></tr>
        """
        if s.exception_type:
            tech_rows += f"""
            <tr><td style="padding:6px 8px; font-weight:600; color:#6B7280;">Exception</td><td style="padding:6px 8px; font-family:monospace; color:#DC2626;">{html.escape(s.exception_type)}: {html.escape(s.exception_message or '')}</td></tr>
            """
        if s.source_file:
            tech_rows += f"""
            <tr><td style="padding:6px 8px; font-weight:600; color:#6B7280;">Source Location</td><td style="padding:6px 8px; font-family:monospace; color:#1F2937;">{html.escape(s.source_file)}:{s.source_line or ''} in {html.escape(s.source_function or '')}()</td></tr>
            """
        if s.confidence_score is not None:
            tech_rows += f"""
            <tr><td style="padding:6px 8px; font-weight:600; color:#6B7280;">Diagnosis Confidence</td><td style="padding:6px 8px; color:#1F2937;">{s.confidence_score:.2f} ({html.escape(s.confidence_category or '')})</td></tr>
            """
        if s.recovery_action:
            tech_rows += f"""
            <tr><td style="padding:6px 8px; font-weight:600; color:#6B7280;">Recovery Action</td><td style="padding:6px 8px; color:#1F2937;">{html.escape(s.recovery_action)} ({s.recovery_duration_seconds or 0:.2f}s)</td></tr>
            """
        if s.container_name:
            tech_rows += f"""
            <tr><td style="padding:6px 8px; font-weight:600; color:#6B7280;">Container</td><td style="padding:6px 8px; font-family:monospace; color:#1F2937;">{html.escape(s.container_name)} ({html.escape(s.container_id[:12] if s.container_id else 'N/A')})</td></tr>
            """
        if s.docker_image:
            tech_rows += f"""
            <tr><td style="padding:6px 8px; font-weight:600; color:#6B7280;">Docker Image</td><td style="padding:6px 8px; font-family:monospace; color:#1F2937;">{html.escape(s.docker_image)}</td></tr>
            """
        if s.git_commit:
            tech_rows += f"""
            <tr><td style="padding:6px 8px; font-weight:600; color:#6B7280;">Git Commit</td><td style="padding:6px 8px; font-family:monospace; color:#1F2937;">{html.escape(s.git_commit[:8])} ({html.escape(s.git_branch or 'main')})</td></tr>
            """
        if s.patch_id:
            tech_rows += f"""<tr><td style="padding:6px 8px; font-weight:600; color:#6B7280;">Patch ID</td><td style="padding:6px 8px; font-family:monospace; color:#1F2937;">{html.escape(s.patch_id)}</td></tr>"""
        if s.approval_id:
            tech_rows += f"""<tr><td style="padding:6px 8px; font-weight:600; color:#6B7280;">Approval ID</td><td style="padding:6px 8px; font-family:monospace; color:#1F2937;">{html.escape(s.approval_id)}</td></tr>"""
        if s.deployment_id:
            tech_rows += f"""<tr><td style="padding:6px 8px; font-weight:600; color:#6B7280;">Deployment ID</td><td style="padding:6px 8px; font-family:monospace; color:#1F2937;">{html.escape(s.deployment_id)}</td></tr>"""
        if s.rollback_id:
            tech_rows += f"""<tr><td style="padding:6px 8px; font-weight:600; color:#6B7280;">Rollback ID</td><td style="padding:6px 8px; font-family:monospace; color:#1F2937;">{html.escape(s.rollback_id)}</td></tr>"""

        # Render Observed Facts vs Inference
        facts_inference_html = ""
        if s.observed_facts or s.dimitri_inference:
            facts_inference_html = f"""
            <div style="background-color:#FFFFFF; border:1px solid #E5E7EB; border-radius:8px; padding:16px; margin-top:20px;">
                <h4 style="margin:0 0 10px 0; font-size:14px; font-weight:700; color:#374151; text-transform:uppercase; letter-spacing:0.5px;">Root Cause & Inferences</h4>
                <div style="margin-bottom:10px;">
                    <span style="font-size:12px; font-weight:700; color:#059669; text-transform:uppercase;">Observed Facts:</span>
                    <p style="margin:4px 0 0 0; font-size:13px; color:#1F2937;">{html.escape(s.observed_facts or 'Exception telemetry observed at runtime.')}</p>
                </div>
                <div>
                    <span style="font-size:12px; font-weight:700; color:#2563EB; text-transform:uppercase;">Dimitri Inference:</span>
                    <p style="margin:4px 0 0 0; font-size:13px; color:#1F2937;">{html.escape(s.dimitri_inference or s.root_cause_analysis or 'Automated diagnosis formulated.')}</p>
                </div>
            </div>
            """

        # Render Code Patch Blocks
        patch_html = ""
        if s.patch_diff or s.patch_before_snippet:
            before_block = ""
            after_block = ""
            if s.patch_before_snippet:
                before_block = f"""
                <div style="margin-bottom:10px;">
                    <span style="font-size:12px; font-weight:700; color:#DC2626;">BEFORE (Original):</span>
                    <pre style="background-color:#1E293B; color:#F8FAFC; padding:10px; border-radius:6px; font-size:12px; overflow-x:auto; margin:4px 0 0 0;"><code>{html.escape(s.patch_before_snippet)}</code></pre>
                </div>
                """
            if s.patch_after_snippet:
                after_block = f"""
                <div style="margin-bottom:10px;">
                    <span style="font-size:12px; font-weight:700; color:#10B981;">AFTER (Proposed Repair):</span>
                    <pre style="background-color:#1E293B; color:#F8FAFC; padding:10px; border-radius:6px; font-size:12px; overflow-x:auto; margin:4px 0 0 0;"><code>{html.escape(s.patch_after_snippet)}</code></pre>
                </div>
                """
            diff_block = ""
            if s.patch_diff:
                diff_block = f"""
                <div>
                    <span style="font-size:12px; font-weight:700; color:#6B7280;">UNIFIED DIFF:</span>
                    <pre style="background-color:#0F172A; color:#E2E8F0; padding:10px; border-radius:6px; font-size:11px; overflow-x:auto; margin:4px 0 0 0;"><code>{html.escape(s.patch_diff)}</code></pre>
                </div>
                """
            patch_html = f"""
            <div style="background-color:#FFFFFF; border:1px solid #E5E7EB; border-radius:8px; padding:16px; margin-top:20px;">
                <h4 style="margin:0 0 10px 0; font-size:14px; font-weight:700; color:#374151; text-transform:uppercase; letter-spacing:0.5px;">Code Repair Proposal</h4>
                {before_block}
                {after_block}
                {diff_block}
            </div>
            """

        # Render Stack Trace Block
        stack_html = ""
        if s.sanitized_stack_trace:
            stack_html = f"""
            <div style="background-color:#FFFFFF; border:1px solid #E5E7EB; border-radius:8px; padding:16px; margin-top:20px;">
                <h4 style="margin:0 0 10px 0; font-size:14px; font-weight:700; color:#374151; text-transform:uppercase; letter-spacing:0.5px;">Sanitized Stack Trace</h4>
                <pre style="background-color:#1E293B; color:#FCA5A5; padding:12px; border-radius:6px; font-size:11px; overflow-x:auto; margin:0; line-height:1.4;"><code>{html.escape(s.sanitized_stack_trace)}</code></pre>
            </div>
            """

        raw_html = f"""<!DOCTYPE html>
<html lang="en">
<head>
    <meta charset="utf-8">
    <meta name="viewport" content="width=device-width, initial-scale=1.0">
    <title>{html.escape(s.incident_title)}</title>
</head>
<body style="margin:0; padding:0; background-color:#F3F4F6; font-family:-apple-system,BlinkMacSystemFont,'Segoe UI',Roboto,Helvetica,Arial,sans-serif; color:#1F2937; line-height:1.5;">
    <table role="presentation" style="width:100%; border-collapse:collapse; background-color:#F3F4F6; padding:24px 0;">
        <tr>
            <td align="center">
                <table role="presentation" style="width:100%; max-width:640px; border-collapse:collapse; background-color:#FFFFFF; border-radius:12px; overflow:hidden; box-shadow:0 4px 6px -1px rgba(0, 0, 0, 0.1), 0 2px 4px -1px rgba(0, 0, 0, 0.06);">
                    
                    <!-- HEADER SECTION -->
                    <tr>
                        <td style="padding:24px 28px; background-color:#0F172A; color:#FFFFFF;">
                            <div style="display:flex; justify-content:space-between; align-items:center; margin-bottom:12px;">
                                <div style="font-size:18px; font-weight:800; letter-spacing:1px; color:#38BDF8;">DIMITRI <span style="font-size:12px; font-weight:400; color:#94A3B8;">Self-Healing Server</span></div>
                                <span style="display:inline-block; padding:4px 10px; font-size:12px; font-weight:700; color:{color_theme['text']}; background-color:{color_theme['bg']}; border:1px solid {color_theme['border']}; border-radius:9999px;">
                                    {html.escape(s.badge_label)}
                                </span>
                            </div>
                            <h1 style="margin:0 0 8px 0; font-size:22px; font-weight:700; color:#FFFFFF; line-height:1.3;">
                                {html.escape(s.incident_title)}
                            </h1>
                            <div style="font-size:13px; color:#94A3B8;">
                                <span><strong>App:</strong> {html.escape(s.application_name)}</span> &bull; 
                                <span><strong>Env:</strong> {html.escape(s.environment)}</span> &bull; 
                                <span><strong>Incident:</strong> {html.escape(s.incident_id)}</span> &bull; 
                                <span><strong>Severity:</strong> {html.escape(s.severity.value)}</span>
                            </div>
                        </td>
                    </tr>

                    <!-- SECTION 2: HUMAN / ADMIN SUMMARY -->
                    <tr>
                        <td style="padding:28px 28px 20px 28px; background-color:#FFFFFF;">
                            <div style="background-color:#F8FAFC; border-left:4px solid {color_theme['pill']}; border-radius:4px; padding:18px 20px; margin-bottom:24px;">
                                <h2 style="margin:0 0 16px 0; font-size:16px; font-weight:700; color:#0F172A; text-transform:uppercase; letter-spacing:0.5px;">Summary Overview</h2>
                                
                                <div style="margin-bottom:12px;">
                                    <div style="font-size:12px; font-weight:700; color:#64748B; text-transform:uppercase;">1. What happened?</div>
                                    <div style="font-size:14px; font-weight:500; color:#1E293B; margin-top:2px;">{html.escape(s.what_happened)}</div>
                                </div>

                                <div style="margin-bottom:12px;">
                                    <div style="font-size:12px; font-weight:700; color:#64748B; text-transform:uppercase;">2. Why did it happen?</div>
                                    <div style="font-size:14px; font-weight:500; color:#1E293B; margin-top:2px;">{html.escape(s.why_it_happened)}</div>
                                </div>

                                <div style="margin-bottom:12px;">
                                    <div style="font-size:12px; font-weight:700; color:#64748B; text-transform:uppercase;">3. What was affected?</div>
                                    <div style="font-size:14px; font-weight:500; color:#1E293B; margin-top:2px;">{html.escape(s.what_was_affected)}</div>
                                </div>

                                <div style="margin-bottom:12px;">
                                    <div style="font-size:12px; font-weight:700; color:#64748B; text-transform:uppercase;">4. What changed?</div>
                                    <div style="font-size:14px; font-weight:500; color:#1E293B; margin-top:2px;">{html.escape(s.what_changed)}</div>
                                </div>

                                <div style="margin-bottom:12px;">
                                    <div style="font-size:12px; font-weight:700; color:#64748B; text-transform:uppercase;">5. What did Dimitri do?</div>
                                    <ul style="margin:4px 0 0 0; padding-left:20px; list-style-type:none;">
                                        {dimitri_actions_html}
                                    </ul>
                                </div>

                                <div style="margin-bottom:12px;">
                                    <div style="font-size:12px; font-weight:700; color:#64748B; text-transform:uppercase;">6. Current Status</div>
                                    <div style="font-size:14px; font-weight:700; color:{color_theme['text']}; margin-top:2px;">{html.escape(s.current_state)}</div>
                                </div>

                                <div>
                                    <div style="font-size:12px; font-weight:700; color:#64748B; text-transform:uppercase;">7. Do I need to do anything?</div>
                                    <div style="font-size:14px; font-weight:600; color:{'#B91C1C' if s.is_action_required else '#047857'}; margin-top:2px;">{html.escape(s.action_required)}</div>
                                </div>
                            </div>

                            <!-- ACTION BUTTONS -->
                            <div style="margin-bottom:24px;">
                                {buttons_html}
                            </div>

                            <!-- SECTION 3: TIMELINE -->
                            {timeline_html}

                            <!-- SECTION 4: WHAT CHANGED MATRIX -->
                            {change_html}

                            <!-- SECTION 7+: TECHNICAL DETAILS -->
                            <div style="border-top:2px solid #E2E8F0; padding-top:24px; margin-top:28px;">
                                <h3 style="margin:0 0 14px 0; font-size:15px; font-weight:700; color:#334155; text-transform:uppercase; letter-spacing:0.5px;">Technical Details</h3>
                                <table style="width:100%; border-collapse:collapse; font-size:13px; background-color:#F8FAFC; border-radius:6px; border:1px solid #E2E8F0;">
                                    {tech_rows}
                                </table>

                                {facts_inference_html}
                                {patch_html}
                                {stack_html}
                            </div>
                        </td>
                    </tr>

                    <!-- FOOTER -->
                    <tr>
                        <td style="padding:18px 28px; background-color:#F1F5F9; border-top:1px solid #E2E8F0; text-align:center; font-size:12px; color:#64748B;">
                            Dimitri Autonomous Self-Healing Server &bull; Automated Telemetry & Communication System<br>
                            Generated at {html.escape(s.timestamp_str)}
                        </td>
                    </tr>
                </table>
            </td>
        </tr>
    </table>
</body>
</html>"""
        return NotificationSanitizer.sanitize(raw_html)
