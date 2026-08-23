"""
Dimitri — Self-Healing Server (Phase 9)
Administrator Notification Engine & SMTP Dispatcher
"""

import abc
import logging
import smtplib
import time
from email.mime.multipart import MIMEMultipart
from email.mime.text import MIMEText
from typing import Dict, List, Optional
from notifications.models import (
    NotificationDeliveryStatus,
    NotificationEventType,
    NotificationRecord,
    NotificationSeverity,
)
from notifications.sanitizer import NotificationSanitizer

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
    """Production-grade administrator notification engine with dry-run, deduplication, and retry logic."""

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

    def format_subject(self, severity: NotificationSeverity, incident_id: str, event_type: NotificationEventType) -> str:
        clean_event = event_type.value.replace("_", " ").title()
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
        """Construct clean, structured alert body."""
        lines = [
            f"DIMITRI SELF-HEALING SERVER ALERT",
            f"==================================================",
            f"Incident ID:    {incident_id}",
            f"Service:        {service}",
            f"Event:          {event_type.value}",
            f"Severity:       {severity.value}",
            f"Timestamp:      {time.strftime('%Y-%m-%d %H:%M:%S UTC', time.gmtime())}",
            f"Description:    {description}",
            f"--------------------------------------------------",
        ]

        if details:
            lines.append("DETAILS & CONTEXT:")
            for k, v in details.items():
                if k in ("traceback", "stack_trace"):
                    sanitized_tb = NotificationSanitizer.sanitize(str(v))
                    lines.append(f"\nTraceback:\n{sanitized_tb}")
                else:
                    sanitized_val = NotificationSanitizer.sanitize(str(v))
                    lines.append(f"  • {k}: {sanitized_val}")
            lines.append("--------------------------------------------------")

        lines.append("RECOMMENDED ADMINISTRATOR ACTION:")
        if severity == NotificationSeverity.CRITICAL:
            lines.append("  Immediate human intervention is required.")
        elif event_type == NotificationEventType.APPROVAL_REQUIRED:
            lines.append("  Action requires explicit approval. Review approval token or run Dimitri approval CLI.")
        elif severity in (NotificationSeverity.ERROR, NotificationSeverity.WARNING):
            lines.append("  Inspect system status and Grafana dashboards on port 3000.")
        else:
            lines.append("  No immediate action required. Dimitri is monitoring system health.")

        return "\n".join(lines)

    def notify(
        self,
        incident_id: str,
        event_type: NotificationEventType,
        severity: NotificationSeverity,
        service: str,
        description: str,
        details: Optional[Dict] = None,
    ) -> NotificationRecord:
        """Dispatch or simulate notification."""
        dedup_key = f"{incident_id}:{event_type.value}"
        notification_id = f"NOTIF-{int(time.time())}-{len(self._sent_notifications)+1:04d}"

        subject = self.format_subject(severity, incident_id, event_type)
        raw_body = self.format_body(incident_id, service, event_type, severity, description, details)
        sanitized_body = NotificationSanitizer.sanitize(raw_body)

        record = NotificationRecord(
            notification_id=notification_id,
            incident_id=incident_id,
            event_type=event_type,
            severity=severity,
            recipient=self.admin_email,
            subject=subject,
            body=sanitized_body,
            status=NotificationDeliveryStatus.PENDING,
            metadata=details or {},
        )

        if self._is_throttled(dedup_key):
            record.status = NotificationDeliveryStatus.THROTTLED
            logger.info("Notification throttled by cooldown: %s (%s)", subject, incident_id)
            self._sent_notifications.append(record)
            return record

        if self.dry_run:
            record.status = NotificationDeliveryStatus.DRY_RUN
            record.sent_at = time.time()
            logger.info(
                "[DRY-RUN NOTIFICATION] To: %s | Subject: %s | Severity: %s",
                self.admin_email,
                subject,
                severity.value,
            )
            self._sent_notifications.append(record)
            return record

        # Real SMTP Delivery with exponential backoff retry
        delivered = False
        last_error = ""

        for attempt in range(1, self.max_retries + 1):
            record.attempt_count = attempt
            try:
                msg = MIMEMultipart()
                msg["From"] = self.smtp_from
                msg["To"] = self.admin_email
                msg["Subject"] = subject
                msg.attach(MIMEText(sanitized_body, "plain"))

                with smtplib.SMTP(self.smtp_host, self.smtp_port, timeout=10) as server:
                    if self.smtp_username and self.smtp_password:
                        server.starttls()
                        server.login(self.smtp_username, self.smtp_password)
                    server.send_message(msg)

                record.status = NotificationDeliveryStatus.SENT
                record.sent_at = time.time()
                delivered = True
                logger.info("Delivered notification %s to %s via SMTP", notification_id, self.admin_email)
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
