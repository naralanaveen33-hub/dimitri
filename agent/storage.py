"""
Dimitri — Self-Healing Server (Phase 4)
Incident Persistence Layer (SQLite Implementation with Extensible Protocol)
"""

import abc
import datetime
import json
import os
import sqlite3
from typing import List, Optional

from models import AuditEvent, Incident, IncidentStatus


class IncidentStorage(abc.ABC):
    """Abstract interface for incident storage backend."""

    @abc.abstractmethod
    def save_incident(self, incident: Incident) -> None:
        """Persist or update an incident and its latest audit events."""
        pass

    @abc.abstractmethod
    def get_incident(self, incident_id: str) -> Optional[Incident]:
        """Retrieve an incident by unique ID."""
        pass

    @abc.abstractmethod
    def get_active_incident(self, service: str = "test-app") -> Optional[Incident]:
        """Retrieve currently active non-resolved incident for a given service."""
        pass

    @abc.abstractmethod
    def list_incidents(
        self, status: Optional[IncidentStatus] = None, limit: int = 100
    ) -> List[Incident]:
        """List past and current incidents with optional status filter."""
        pass

    @abc.abstractmethod
    def next_incident_id(self) -> str:
        """Generate next sequential unique incident ID."""
        pass


class SQLiteIncidentStorage(IncidentStorage):
    """Production-quality SQLite storage implementation."""

    def __init__(self, db_path: str = "./data/incidents.db") -> None:
        self.db_path = db_path
        os.makedirs(os.path.dirname(os.path.abspath(db_path)), exist_ok=True)
        self._init_db()

    def _get_connection(self) -> sqlite3.Connection:
        conn = sqlite3.connect(self.db_path, timeout=10.0)
        conn.row_factory = sqlite3.Row
        return conn

    def _init_db(self) -> None:
        with self._get_connection() as conn:
            cursor = conn.cursor()
            cursor.execute(
                """
                CREATE TABLE IF NOT EXISTS incidents (
                    incident_id TEXT PRIMARY KEY,
                    created_at TEXT NOT NULL,
                    updated_at TEXT NOT NULL,
                    service TEXT NOT NULL,
                    failure_type TEXT NOT NULL,
                    severity TEXT NOT NULL,
                    status TEXT NOT NULL,
                    detection_source TEXT NOT NULL,
                    description TEXT NOT NULL,
                    diagnosis TEXT,
                    recovery_action TEXT,
                    recovery_attempts INTEGER NOT NULL DEFAULT 0,
                    recovery_result TEXT,
                    resolved_at TEXT,
                    error_details TEXT,
                    audit_trail TEXT
                )
                """
            )
            cursor.execute(
                """
                CREATE TABLE IF NOT EXISTS incident_audit_events (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    incident_id TEXT NOT NULL,
                    timestamp TEXT NOT NULL,
                    event_type TEXT NOT NULL,
                    service TEXT NOT NULL,
                    action TEXT,
                    attempt INTEGER,
                    result TEXT,
                    details TEXT,
                    FOREIGN KEY (incident_id) REFERENCES incidents (incident_id)
                )
                """
            )
            cursor.execute(
                "CREATE INDEX IF NOT EXISTS idx_incidents_status ON incidents (status)"
            )
            cursor.execute(
                "CREATE INDEX IF NOT EXISTS idx_audit_incident ON incident_audit_events (incident_id)"
            )
            conn.commit()

    def next_incident_id(self) -> str:
        current_year = datetime.datetime.now(datetime.timezone.utc).year
        with self._get_connection() as conn:
            cursor = conn.cursor()
            cursor.execute(
                "SELECT COUNT(*) as count FROM incidents WHERE incident_id LIKE ?",
                (f"INC-{current_year}-%",),
            )
            count = cursor.fetchone()["count"] + 1
            return f"INC-{current_year}-{count:06d}"

    def save_incident(self, incident: Incident) -> None:
        with self._get_connection() as conn:
            cursor = conn.cursor()
            cursor.execute(
                """
                INSERT INTO incidents (
                    incident_id, created_at, updated_at, service, failure_type,
                    severity, status, detection_source, description, diagnosis,
                    recovery_action, recovery_attempts, recovery_result, resolved_at,
                    error_details, audit_trail
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                ON CONFLICT(incident_id) DO UPDATE SET
                    updated_at = excluded.updated_at,
                    status = excluded.status,
                    diagnosis = excluded.diagnosis,
                    recovery_action = excluded.recovery_action,
                    recovery_attempts = excluded.recovery_attempts,
                    recovery_result = excluded.recovery_result,
                    resolved_at = excluded.resolved_at,
                    error_details = excluded.error_details,
                    audit_trail = excluded.audit_trail
                """,
                (
                    incident.incident_id,
                    incident.created_at,
                    incident.updated_at,
                    incident.service,
                    incident.failure_type.value,
                    incident.severity.value,
                    incident.status.value,
                    incident.detection_source,
                    incident.description,
                    incident.diagnosis,
                    incident.recovery_action.value if incident.recovery_action else None,
                    incident.recovery_attempts,
                    incident.recovery_result,
                    incident.resolved_at,
                    json.dumps(incident.error_details) if incident.error_details else None,
                    json.dumps([e.model_dump() for e in incident.audit_trail]),
                ),
            )

            # Persist latest audit events
            for event in incident.audit_trail:
                cursor.execute(
                    """
                    INSERT OR IGNORE INTO incident_audit_events (
                        incident_id, timestamp, event_type, service, action,
                        attempt, result, details
                    ) VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                    """,
                    (
                        event.incident_id,
                        event.timestamp,
                        event.event_type,
                        event.service,
                        event.action,
                        event.attempt,
                        event.result,
                        json.dumps(event.details) if event.details else None,
                    ),
                )
            conn.commit()

    def get_incident(self, incident_id: str) -> Optional[Incident]:
        with self._get_connection() as conn:
            cursor = conn.cursor()
            cursor.execute(
                "SELECT * FROM incidents WHERE incident_id = ?", (incident_id,)
            )
            row = cursor.fetchone()
            if not row:
                return None
            return self._row_to_incident(row)

    def get_active_incident(self, service: str = "test-app") -> Optional[Incident]:
        with self._get_connection() as conn:
            cursor = conn.cursor()
            cursor.execute(
                """
                SELECT * FROM incidents
                WHERE service = ? AND status NOT IN ('RESOLVED', 'FAILED', 'ESCALATED')
                ORDER BY created_at DESC LIMIT 1
                """,
                (service,),
            )
            row = cursor.fetchone()
            if not row:
                return None
            return self._row_to_incident(row)

    def list_incidents(
        self, status: Optional[IncidentStatus] = None, limit: int = 100
    ) -> List[Incident]:
        with self._get_connection() as conn:
            cursor = conn.cursor()
            if status:
                cursor.execute(
                    "SELECT * FROM incidents WHERE status = ? ORDER BY created_at DESC LIMIT ?",
                    (status.value, limit),
                )
            else:
                cursor.execute(
                    "SELECT * FROM incidents ORDER BY created_at DESC LIMIT ?",
                    (limit,),
                )
            rows = cursor.fetchall()
            return [self._row_to_incident(r) for r in rows]

    def _row_to_incident(self, row: sqlite3.Row) -> Incident:
        audit_raw = json.loads(row["audit_trail"]) if row["audit_trail"] else []
        error_details = (
            json.loads(row["error_details"]) if row["error_details"] else None
        )
        return Incident(
            incident_id=row["incident_id"],
            created_at=row["created_at"],
            updated_at=row["updated_at"],
            service=row["service"],
            failure_type=row["failure_type"],
            severity=row["severity"],
            status=row["status"],
            detection_source=row["detection_source"],
            description=row["description"],
            diagnosis=row["diagnosis"],
            recovery_action=row["recovery_action"],
            recovery_attempts=row["recovery_attempts"],
            recovery_result=row["recovery_result"],
            resolved_at=row["resolved_at"],
            error_details=error_details,
            audit_trail=[AuditEvent(**e) for e in audit_raw],
        )
