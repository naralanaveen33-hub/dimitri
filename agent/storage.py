"""
Dimitri — Self-Healing Server (Phase 7)
SQLite Incident Ledger & Persistence Layer with Automatic Schema Migration
"""

import abc
import datetime
import json
import logging
import os
import sqlite3
from typing import Any, Dict, List, Optional

from approvals.models import ApprovalRecord, ApprovalStatus
from models import AuditEvent, FailureType, Incident, IncidentSeverity, IncidentStatus, RecoveryAction
from notifications.models import NotificationDeliveryStatus, NotificationEventType, NotificationRecord, NotificationSeverity

logger = logging.getLogger("dimitri.storage")


class IncidentStorage(abc.ABC):
    """Abstract interface for Dimitri incident ledger."""

    @abc.abstractmethod
    def save_incident(self, incident: Incident) -> None:
        raise NotImplementedError

    @abc.abstractmethod
    def get_incident(self, incident_id: str) -> Optional[Incident]:
        raise NotImplementedError

    @abc.abstractmethod
    def get_active_incident(self, service: str) -> Optional[Incident]:
        raise NotImplementedError

    @abc.abstractmethod
    def list_incidents(self, limit: int = 50) -> List[Incident]:
        raise NotImplementedError

    @abc.abstractmethod
    def next_incident_id(self) -> str:
        raise NotImplementedError


class SQLiteIncidentStorage(IncidentStorage):
    """Production-grade SQLite persistence backend."""

    def __init__(self, db_path: str) -> None:
        self.db_path = db_path
        os.makedirs(os.path.dirname(os.path.abspath(db_path)), exist_ok=True)
        self._init_db()

    def _get_connection(self) -> sqlite3.Connection:
        conn = sqlite3.connect(self.db_path)
        conn.row_factory = sqlite3.Row
        return conn

    def _init_db(self) -> None:
        """Initialize or upgrade database schema."""
        with self._get_connection() as conn:
            cursor = conn.cursor()
            cursor.execute(
                """
                CREATE TABLE IF NOT EXISTS incidents (
                    incident_id TEXT PRIMARY KEY,
                    service TEXT NOT NULL,
                    failure_type TEXT NOT NULL,
                    severity TEXT NOT NULL,
                    status TEXT NOT NULL,
                    detection_source TEXT,
                    description TEXT,
                    error_details TEXT,
                    diagnosis TEXT,
                    recovery_action TEXT,
                    recovery_attempts INTEGER DEFAULT 0,
                    exception_type TEXT,
                    traceback_str TEXT,
                    source_file TEXT,
                    source_line INTEGER,
                    source_function TEXT,
                    confidence REAL,
                    confidence_category TEXT,
                    risk_level TEXT,
                    proposed_repair TEXT,
                    evidence_data TEXT,
                    patch_id TEXT,
                    patch_branch TEXT,
                    patch_diff TEXT,
                    patch_validation_report TEXT,
                    sandbox_validation_report TEXT,
                    staging_deployment_report TEXT,
                    rollback_report TEXT,
                    approval_id TEXT,
                    notifications_sent TEXT,
                    created_at TEXT NOT NULL,
                    updated_at TEXT NOT NULL,
                    resolved_at TEXT,
                    audit_trail TEXT NOT NULL
                )
                """
            )

            cursor.execute(
                """
                CREATE TABLE IF NOT EXISTS notifications (
                    notification_id TEXT PRIMARY KEY,
                    incident_id TEXT NOT NULL,
                    event_type TEXT NOT NULL,
                    severity TEXT NOT NULL,
                    recipient TEXT NOT NULL,
                    subject TEXT NOT NULL,
                    body TEXT NOT NULL,
                    status TEXT NOT NULL,
                    attempt_count INTEGER DEFAULT 0,
                    created_at REAL NOT NULL,
                    sent_at REAL,
                    error_message TEXT,
                    metadata TEXT
                )
                """
            )

            cursor.execute(
                """
                CREATE TABLE IF NOT EXISTS approvals (
                    approval_id TEXT PRIMARY KEY,
                    incident_id TEXT NOT NULL,
                    requested_action TEXT NOT NULL,
                    required_level INTEGER NOT NULL,
                    current_level INTEGER NOT NULL,
                    status TEXT NOT NULL,
                    approver TEXT,
                    decision_reason TEXT,
                    approval_token TEXT NOT NULL,
                    created_at REAL NOT NULL,
                    expires_at REAL NOT NULL,
                    decision_at REAL,
                    metadata TEXT
                )
                """
            )

            cursor.execute(
                """
                CREATE TABLE IF NOT EXISTS production_deployments (
                    deployment_id TEXT PRIMARY KEY,
                    incident_id TEXT NOT NULL,
                    approval_id TEXT NOT NULL,
                    repair_commit TEXT NOT NULL,
                    candidate_image_digest TEXT NOT NULL,
                    current_stage TEXT NOT NULL,
                    verdict TEXT NOT NULL,
                    pre_snapshot TEXT,
                    canary_report TEXT,
                    rollback_report TEXT,
                    post_monitoring_status TEXT,
                    failure_reasons TEXT,
                    started_at REAL NOT NULL,
                    completed_at REAL,
                    duration_seconds REAL DEFAULT 0.0,
                    metadata TEXT
                )
                """
            )

            # Auto-migration: Check for missing columns and alter table if needed
            cursor.execute("PRAGMA table_info(incidents)")
            existing_columns = {row["name"] for row in cursor.fetchall()}

            new_columns = [
                ("exception_type", "TEXT"),
                ("traceback_str", "TEXT"),
                ("source_file", "TEXT"),
                ("source_line", "INTEGER"),
                ("source_function", "TEXT"),
                ("confidence", "REAL"),
                ("confidence_category", "TEXT"),
                ("risk_level", "TEXT"),
                ("proposed_repair", "TEXT"),
                ("evidence_data", "TEXT"),
                ("patch_id", "TEXT"),
                ("patch_branch", "TEXT"),
                ("patch_diff", "TEXT"),
                ("patch_validation_report", "TEXT"),
                ("sandbox_validation_report", "TEXT"),
                ("staging_deployment_report", "TEXT"),
                ("rollback_report", "TEXT"),
                ("approval_id", "TEXT"),
                ("notifications_sent", "TEXT"),
                ("production_deployment_report", "TEXT"),
                ("production_rollback_report", "TEXT"),
            ]

            for col_name, col_type in new_columns:
                if col_name not in existing_columns:
                    logger.info("Migrating SQLite schema: Adding column %s %s", col_name, col_type)
                    cursor.execute(f"ALTER TABLE incidents ADD COLUMN {col_name} {col_type}")

            cursor.execute(
                "CREATE INDEX IF NOT EXISTS idx_incidents_service_status ON incidents (service, status)"
            )
            cursor.execute(
                "CREATE INDEX IF NOT EXISTS idx_incidents_created_at ON incidents (created_at)"
            )
            cursor.execute(
                "CREATE INDEX IF NOT EXISTS idx_notifications_incident ON notifications (incident_id)"
            )
            cursor.execute(
                "CREATE INDEX IF NOT EXISTS idx_approvals_incident ON approvals (incident_id)"
            )
            cursor.execute(
                "CREATE INDEX IF NOT EXISTS idx_prod_deployments_incident ON production_deployments (incident_id)"
            )
            conn.commit()

    def next_incident_id(self) -> str:
        """Generate sequential, human-readable ID e.g. INC-2026-000001."""
        year = datetime.datetime.now(datetime.timezone.utc).year
        prefix = f"INC-{year}-"
        with self._get_connection() as conn:
            cursor = conn.cursor()
            cursor.execute(
                "SELECT COUNT(*) FROM incidents WHERE incident_id LIKE ?",
                (f"{prefix}%",),
            )
            count = cursor.fetchone()[0]
            next_num = count + 1
            return f"{prefix}{next_num:06d}"

    def save_incident(self, incident: Incident) -> None:
        """Atomically insert or replace incident."""
        with self._get_connection() as conn:
            cursor = conn.cursor()
            cursor.execute(
                """
                INSERT OR REPLACE INTO incidents (
                    incident_id, service, failure_type, severity, status,
                    detection_source, description, error_details, diagnosis,
                    recovery_action, recovery_attempts, exception_type, traceback_str,
                    source_file, source_line, source_function, confidence,
                    confidence_category, risk_level, proposed_repair, evidence_data,
                    patch_id, patch_branch, patch_diff, patch_validation_report,
                    sandbox_validation_report, staging_deployment_report, rollback_report,
                    approval_id, notifications_sent, production_deployment_report, production_rollback_report,
                    created_at, updated_at, resolved_at, audit_trail
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    incident.incident_id,
                    incident.service,
                    incident.failure_type.value,
                    incident.severity.value,
                    incident.status.value,
                    incident.detection_source,
                    incident.description,
                    json.dumps(incident.error_details),
                    incident.diagnosis,
                    incident.recovery_action.value if incident.recovery_action else None,
                    incident.recovery_attempts,
                    incident.exception_type,
                    incident.traceback_str,
                    incident.source_file,
                    incident.source_line,
                    incident.source_function,
                    incident.confidence,
                    incident.confidence_category,
                    incident.risk_level,
                    json.dumps(incident.proposed_repair) if incident.proposed_repair else None,
                    json.dumps(incident.evidence_data) if incident.evidence_data else None,
                    incident.patch_id,
                    incident.patch_branch,
                    incident.patch_diff,
                    json.dumps(incident.patch_validation_report) if incident.patch_validation_report else None,
                    json.dumps(incident.sandbox_validation_report) if incident.sandbox_validation_report else None,
                    json.dumps(incident.staging_deployment_report) if incident.staging_deployment_report else None,
                    json.dumps(incident.rollback_report) if incident.rollback_report else None,
                    incident.approval_id,
                    json.dumps(incident.notifications_sent),
                    json.dumps(incident.production_deployment_report) if incident.production_deployment_report else None,
                    json.dumps(incident.production_rollback_report) if incident.production_rollback_report else None,
                    incident.created_at.isoformat(),
                    incident.updated_at.isoformat(),
                    incident.resolved_at.isoformat() if incident.resolved_at else None,
                    json.dumps([e.model_dump(mode="json") for e in incident.audit_trail]),
                ),
            )
            conn.commit()

    def _row_to_incident(self, row: sqlite3.Row) -> Incident:
        audit_raw = json.loads(row["audit_trail"]) if row["audit_trail"] else []
        audit_events = [AuditEvent(**e) for e in audit_raw]

        keys = row.keys()
        return Incident(
            incident_id=row["incident_id"],
            service=row["service"],
            failure_type=FailureType(row["failure_type"]),
            severity=IncidentSeverity(row["severity"]),
            status=IncidentStatus(row["status"]),
            detection_source=row["detection_source"] or "health_probe",
            description=row["description"] or "",
            error_details=json.loads(row["error_details"]) if row["error_details"] else {},
            diagnosis=row["diagnosis"],
            recovery_action=RecoveryAction(row["recovery_action"]) if row["recovery_action"] else None,
            recovery_attempts=row["recovery_attempts"],
            exception_type=row["exception_type"] if "exception_type" in keys else None,
            traceback_str=row["traceback_str"] if "traceback_str" in keys else None,
            source_file=row["source_file"] if "source_file" in keys else None,
            source_line=row["source_line"] if "source_line" in keys else None,
            source_function=row["source_function"] if "source_function" in keys else None,
            confidence=row["confidence"] if "confidence" in keys else None,
            confidence_category=row["confidence_category"] if "confidence_category" in keys else None,
            risk_level=row["risk_level"] if "risk_level" in keys else None,
            proposed_repair=json.loads(row["proposed_repair"]) if ("proposed_repair" in keys and row["proposed_repair"]) else None,
            evidence_data=json.loads(row["evidence_data"]) if ("evidence_data" in keys and row["evidence_data"]) else None,
            patch_id=row["patch_id"] if "patch_id" in keys else None,
            patch_branch=row["patch_branch"] if "patch_branch" in keys else None,
            patch_diff=row["patch_diff"] if "patch_diff" in keys else None,
            patch_validation_report=json.loads(row["patch_validation_report"]) if ("patch_validation_report" in keys and row["patch_validation_report"]) else None,
            sandbox_validation_report=json.loads(row["sandbox_validation_report"]) if ("sandbox_validation_report" in keys and row["sandbox_validation_report"]) else None,
            staging_deployment_report=json.loads(row["staging_deployment_report"]) if ("staging_deployment_report" in keys and row["staging_deployment_report"]) else None,
            rollback_report=json.loads(row["rollback_report"]) if ("rollback_report" in keys and row["rollback_report"]) else None,
            approval_id=row["approval_id"] if "approval_id" in keys else None,
            notifications_sent=json.loads(row["notifications_sent"]) if ("notifications_sent" in keys and row["notifications_sent"]) else [],
            production_deployment_report=json.loads(row["production_deployment_report"]) if ("production_deployment_report" in keys and row["production_deployment_report"]) else None,
            production_rollback_report=json.loads(row["production_rollback_report"]) if ("production_rollback_report" in keys and row["production_rollback_report"]) else None,
            created_at=datetime.datetime.fromisoformat(row["created_at"]),
            updated_at=datetime.datetime.fromisoformat(row["updated_at"]),
            resolved_at=datetime.datetime.fromisoformat(row["resolved_at"]) if row["resolved_at"] else None,
            audit_trail=audit_events,
        )

    def get_incident(self, incident_id: str) -> Optional[Incident]:
        with self._get_connection() as conn:
            cursor = conn.cursor()
            cursor.execute("SELECT * FROM incidents WHERE incident_id = ?", (incident_id,))
            row = cursor.fetchone()
            if not row:
                return None
            return self._row_to_incident(row)

    def get_active_incident(self, service: str) -> Optional[Incident]:
        """Return the currently unresolved incident for service, if any."""
        with self._get_connection() as conn:
            cursor = conn.cursor()
            cursor.execute(
                """
                SELECT * FROM incidents 
                WHERE service = ? 
                  AND status NOT IN ('RESOLVED', 'FAILED', 'ESCALATED', 'WAITING_FOR_REPAIR', 'PATCH_PROPOSED', 'PATCH_ACCEPTED', 'PATCH_REJECTED', 'STAGING_VALIDATED', 'ROLLED_BACK', 'CANARY_VALIDATED', 'PRODUCTION_VALIDATED', 'PRODUCTION_ROLLED_BACK')
                ORDER BY created_at DESC LIMIT 1
                """,
                (service,),
            )
            row = cursor.fetchone()
            if not row:
                return None
            return self._row_to_incident(row)

    def list_incidents(self, limit: int = 50) -> List[Incident]:
        with self._get_connection() as conn:
            cursor = conn.cursor()
            cursor.execute(
                "SELECT * FROM incidents ORDER BY created_at DESC LIMIT ?",
                (limit,),
            )
            rows = cursor.fetchall()
            return [self._row_to_incident(r) for r in rows]

    # Notifications CRUD
    def save_notification(self, record: NotificationRecord) -> None:
        with self._get_connection() as conn:
            cursor = conn.cursor()
            cursor.execute(
                """
                INSERT OR REPLACE INTO notifications (
                    notification_id, incident_id, event_type, severity, recipient,
                    subject, body, status, attempt_count, created_at, sent_at,
                    error_message, metadata
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    record.notification_id,
                    record.incident_id,
                    record.event_type.value,
                    record.severity.value,
                    record.recipient,
                    record.subject,
                    record.body,
                    record.status.value,
                    record.attempt_count,
                    record.created_at,
                    record.sent_at,
                    record.error_message,
                    json.dumps(record.metadata),
                ),
            )
            conn.commit()

    def get_notifications_for_incident(self, incident_id: str) -> List[NotificationRecord]:
        with self._get_connection() as conn:
            cursor = conn.cursor()
            cursor.execute(
                "SELECT * FROM notifications WHERE incident_id = ? ORDER BY created_at ASC",
                (incident_id,),
            )
            rows = cursor.fetchall()
            return [
                NotificationRecord(
                    notification_id=r["notification_id"],
                    incident_id=r["incident_id"],
                    event_type=NotificationEventType(r["event_type"]),
                    severity=NotificationSeverity(r["severity"]),
                    recipient=r["recipient"],
                    subject=r["subject"],
                    body=r["body"],
                    status=NotificationDeliveryStatus(r["status"]),
                    attempt_count=r["attempt_count"],
                    created_at=r["created_at"],
                    sent_at=r["sent_at"],
                    error_message=r["error_message"],
                    metadata=json.loads(r["metadata"]) if r["metadata"] else {},
                )
                for r in rows
            ]

    # Approvals CRUD
    def save_approval(self, record: ApprovalRecord) -> None:
        with self._get_connection() as conn:
            cursor = conn.cursor()
            cursor.execute(
                """
                INSERT OR REPLACE INTO approvals (
                    approval_id, incident_id, requested_action, required_level,
                    current_level, status, approver, decision_reason, approval_token,
                    created_at, expires_at, decision_at, metadata
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    record.approval_id,
                    record.incident_id,
                    record.requested_action,
                    record.required_level,
                    record.current_level,
                    record.status.value,
                    record.approver,
                    record.decision_reason,
                    record.approval_token,
                    record.created_at,
                    record.expires_at,
                    record.decision_at,
                    json.dumps(record.metadata),
                ),
            )
            conn.commit()

    def get_approval(self, approval_id: str) -> Optional[ApprovalRecord]:
        with self._get_connection() as conn:
            cursor = conn.cursor()
            cursor.execute("SELECT * FROM approvals WHERE approval_id = ?", (approval_id,))
            r = cursor.fetchone()
            if not r:
                return None
            return ApprovalRecord(
                approval_id=r["approval_id"],
                incident_id=r["incident_id"],
                requested_action=r["requested_action"],
                required_level=r["required_level"],
                current_level=r["current_level"],
                status=ApprovalStatus(r["status"]),
                approver=r["approver"],
                decision_reason=r["decision_reason"],
                approval_token=r["approval_token"],
                created_at=r["created_at"],
                expires_at=r["expires_at"],
                decision_at=r["decision_at"],
                metadata=json.loads(r["metadata"]) if r["metadata"] else {},
            )

    def get_pending_approvals(self) -> List[ApprovalRecord]:
        with self._get_connection() as conn:
            cursor = conn.cursor()
            cursor.execute("SELECT * FROM approvals WHERE status = 'PENDING' ORDER BY created_at DESC")
            rows = cursor.fetchall()
            return [
                ApprovalRecord(
                    approval_id=r["approval_id"],
                    incident_id=r["incident_id"],
                    requested_action=r["requested_action"],
                    required_level=r["required_level"],
                    current_level=r["current_level"],
                    status=ApprovalStatus(r["status"]),
                    approver=r["approver"],
                    decision_reason=r["decision_reason"],
                    approval_token=r["approval_token"],
                    created_at=r["created_at"],
                    expires_at=r["expires_at"],
                    decision_at=r["decision_at"],
                    metadata=json.loads(r["metadata"]) if r["metadata"] else {},
                )
                for r in rows
            ]

    # =========================================================================
    # Phase 10 Production Deployment CRUD
    # =========================================================================
    def save_production_deployment(self, report: Any) -> None:
        """Atomically persist or update a production deployment report."""
        with self._get_connection() as conn:
            cursor = conn.cursor()
            cursor.execute(
                """
                INSERT OR REPLACE INTO production_deployments (
                    deployment_id, incident_id, approval_id, repair_commit,
                    candidate_image_digest, current_stage, verdict, pre_snapshot,
                    canary_report, rollback_report, post_monitoring_status,
                    failure_reasons, started_at, completed_at, duration_seconds, metadata
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    report.deployment_id,
                    report.incident_id,
                    report.approval_id,
                    report.repair_commit,
                    report.candidate_image_digest,
                    report.current_stage.value,
                    report.verdict.value,
                    json.dumps(report.pre_snapshot.model_dump()) if report.pre_snapshot else None,
                    json.dumps(report.canary_report.model_dump()) if report.canary_report else None,
                    json.dumps(report.rollback_report.model_dump()) if report.rollback_report else None,
                    report.post_monitoring_status,
                    json.dumps(report.failure_reasons),
                    report.started_at,
                    report.completed_at,
                    report.duration_seconds,
                    json.dumps(report.metadata),
                ),
            )
            conn.commit()

    def get_production_deployment(self, deployment_id: str) -> Optional[Dict[str, Any]]:
        with self._get_connection() as conn:
            cursor = conn.cursor()
            cursor.execute("SELECT * FROM production_deployments WHERE deployment_id = ?", (deployment_id,))
            r = cursor.fetchone()
            if not r:
                return None
            return dict(r)

    def list_production_deployments(self, incident_id: Optional[str] = None) -> List[Dict[str, Any]]:
        with self._get_connection() as conn:
            cursor = conn.cursor()
            if incident_id:
                cursor.execute(
                    "SELECT * FROM production_deployments WHERE incident_id = ? ORDER BY started_at DESC",
                    (incident_id,),
                )
            else:
                cursor.execute("SELECT * FROM production_deployments ORDER BY started_at DESC")
            return [dict(r) for r in cursor.fetchall()]
