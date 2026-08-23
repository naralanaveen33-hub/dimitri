"""
Dimitri — Self-Healing Server (Phase 13)
Administrator Notification Engine & Dual-Level Incident Communication Dispatcher
"""

import abc
import logging
import smtplib
import time
from email.mime.multipart import MIMEMultipart
from email.mime.text import MIMEText
from typing import Dict, List, Optional
from notifications.models import (
    IncidentStory,
    NotificationDeliveryStatus,
    NotificationEventType,
    NotificationRecord,
    NotificationSeverity,
)
from notifications.sanitizer import NotificationSanitizer
from notifications.template_renderer import TemplateRenderer

logger = logging.getLogger("dimitri.notifications.notifier")


class EmailNotifierProtocol(abc.ABC):
    """Protocol interface for administrator notifications."""

    @abc.abstractmethod
    def notify(
        self,
        incident_id: str,
        event_type: NotificationEventType,
        severity: NotificationSeverity,
        service: str,
        description: str,
        details: Optional[Dict] = None,
    ) -> NotificationRecord:
        pass


class EmailNotifier(EmailNotifierProtocol):
    """
    Production-grade administrator notification engine.
    Renders dual-level (Human Summary + Forensic Details) responsive HTML & Plain Text emails
    with secret sanitization, deduplication, retry, and dry-run safety.
    """

    def __init__(
        self,
        smtp_host: str = "localhost",
        smtp_port: int = 587,
        smtp_username: Optional[str] = None,
        smtp_password: Optional[str] = None,
        smtp_from: str = "dimitri-alerts@localhost",
        admin_email: str = "admin@localhost",
        dry_run: bool = True,
        dedup_cooldown_seconds: float = 60.0,
        max_retries: int = 3,
    ) -> None:
        self.smtp_host = smtp_host
        self.smtp_port = smtp_port
        self.smtp_username = smtp_username
        self.smtp_password = smtp_password
        self.smtp_from = smtp_from
        self.admin_email = admin_email
        self.dry_run = dry_run
        self.dedup_cooldown_seconds = dedup_cooldown_seconds
        self.max_retries = max_retries
        self._recent_events: Dict[str, float] = {}  # key -> last timestamp
        self._sent_notifications: List[NotificationRecord] = []

    def _is_throttled(self, key: str) -> bool:
        """Check if notification is throttled by deduplication cooldown."""
        now = time.time()
        last_time = self._recent_events.get(key, 0.0)
        if now - last_time < self.dedup_cooldown_seconds:
            return True
        self._recent_events[key] = now
        return False

    def format_subject(self, severity: NotificationSeverity, incident_id: str, event_type: NotificationEventType, custom_title: Optional[str] = None) -> str:
        clean_event = event_type.value.replace("_", " ").title()
        if custom_title:
            return f"[Dimitri][{severity.value}] {custom_title} ({incident_id})"
        return f"[Dimitri][{severity.value}] Incident {incident_id} — {clean_event}"

    def format_body(
        self,
        incident_id: str,
        service: str,
        event_type: NotificationEventType,
        severity: NotificationSeverity,
        description: str,
        details: Optional[Dict] = None,
    ) -> str:
        """Constructs plain text body using TemplateRenderer for backward compatibility."""
        story = TemplateRenderer.build_story_from_incident_data(
            incident_id=incident_id,
            event_type=event_type,
            severity=severity,
            service=service,
            description=description,
            details=details,
        )
        return TemplateRenderer.render_plain_text(story)

    def notify_story(
        self,
        story: IncidentStory,
        recipient: Optional[str] = None,
    ) -> NotificationRecord:
        """Dispatch a fully formed IncidentStory."""
        target_email = recipient or self.admin_email
        dedup_key = f"{story.incident_id}:{story.event_type.value}"
        notification_id = f"NOTIF-{int(time.time())}-{len(self._sent_notifications)+1:04d}"

        subject = self.format_subject(story.severity, story.incident_id, story.event_type, story.incident_title)
        plain_body = TemplateRenderer.render_plain_text(story)
        html_body = TemplateRenderer.render_html(story)

        record = NotificationRecord(
            notification_id=notification_id,
            incident_id=story.incident_id,
            event_type=story.event_type,
            severity=story.severity,
            recipient=target_email,
            subject=subject,
            body=plain_body,
            html_body=html_body,
            story=story,
            status=NotificationDeliveryStatus.PENDING,
            metadata={"badge_label": story.badge_label, "badge_color": story.badge_color.value},
        )

        if self._is_throttled(dedup_key):
            record.status = NotificationDeliveryStatus.THROTTLED
            logger.info("Notification throttled by cooldown: %s (%s)", subject, story.incident_id)
            self._sent_notifications.append(record)
            return record

        if self.dry_run:
            record.status = NotificationDeliveryStatus.DRY_RUN
            record.sent_at = time.time()
            logger.info(
                "[DRY-RUN NOTIFICATION] To: %s | Subject: %s | Badge: %s",
                target_email,
                subject,
                story.badge_label,
            )
            self._sent_notifications.append(record)
            return record

        # Real SMTP Delivery with exponential backoff retry and multipart HTML/text
        delivered = False
        last_error = ""

        for attempt in range(1, self.max_retries + 1):
            record.attempt_count = attempt
            try:
                msg = MIMEMultipart("alternative")
                msg["From"] = self.smtp_from
                msg["To"] = target_email
                msg["Subject"] = subject

                # Attach plain text part first, then HTML part (standard multipart/alternative)
                part1 = MIMEText(plain_body, "plain", "utf-8")
                part2 = MIMEText(html_body, "html", "utf-8")
                msg.attach(part1)
                msg.attach(part2)

                with smtplib.SMTP(self.smtp_host, self.smtp_port, timeout=10) as server:
                    if self.smtp_username and self.smtp_password:
                        server.starttls()
                        server.login(self.smtp_username, self.smtp_password)
                    server.send_message(msg)

                record.status = NotificationDeliveryStatus.SENT
                record.sent_at = time.time()
                delivered = True
                logger.info("Delivered dual-level notification %s to %s via SMTP", notification_id, target_email)
                break

            except Exception as exc:
                last_error = str(exc)
                logger.warning("SMTP attempt %d/%d failed for %s: %s", attempt, self.max_retries, notification_id, exc)
                time.sleep(0.5 * (2 ** (attempt - 1)))

        if not delivered:
            record.status = NotificationDeliveryStatus.FAILED
            record.error_message = last_error
            logger.error("NOTIFICATION_FAILED: Could not deliver %s after %d attempts: %s", notification_id, self.max_retries, last_error)

        self._sent_notifications.append(record)
        return record

    def notify(
        self,
        incident_id: str,
        event_type: NotificationEventType,
        severity: NotificationSeverity,
        service: str = "test-app",
        description: str = "",
        details: Optional[Dict] = None,
    ) -> NotificationRecord:
        """Constructs an IncidentStory and dispatches dual-level notification."""
        story = TemplateRenderer.build_story_from_incident_data(
            incident_id=incident_id,
            event_type=event_type,
            severity=severity,
            service=service,
            description=description,
            details=details,
        )
        return self.notify_story(story)
