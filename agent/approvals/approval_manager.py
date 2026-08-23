"""
Dimitri — Self-Healing Server (Phase 9)
Human-in-the-Loop Approval Manager
"""

import hmac
import logging
import os
import secrets
import time
from typing import Dict, List, Optional
from approvals.models import ApprovalRecord, ApprovalStatus

logger = logging.getLogger("dimitri.approvals.manager")


class ApprovalSecurityError(Exception):
    """Raised when an invalid token, expired approval, or unauthorized request is detected."""
    pass


class ApprovalManager:
    """Safely manages human-in-the-loop authorization requests, single-use tokens, and expiration."""

    def __init__(self, secret_key: Optional[str] = None) -> None:
        self.secret_key = secret_key or os.getenv("DIMITRI_APPROVAL_SECRET", secrets.token_hex(32))
        self._approvals: Dict[str, ApprovalRecord] = {}

    def request_approval(
        self,
        incident_id: str,
        requested_action: str,
        required_level: int,
        current_level: int,
        timeout_seconds: float = 3600.0,
        metadata: Optional[Dict] = None,
    ) -> ApprovalRecord:
        """Create a new time-limited approval request."""
        approval_id = f"APP-{int(time.time())}-{secrets.token_hex(4).upper()}"
        raw_token = secrets.token_hex(16)
        token = hmac.new(self.secret_key.encode("utf-8"), raw_token.encode("utf-8"), "sha256").hexdigest()[:32]
        now = time.time()
        expires_at = now + timeout_seconds

        record = ApprovalRecord(
            approval_id=approval_id,
            incident_id=incident_id,
            requested_action=requested_action,
            required_level=required_level,
            current_level=current_level,
            status=ApprovalStatus.PENDING,
            approval_token=token,
            created_at=now,
            expires_at=expires_at,
            metadata=metadata or {},
        )
        self._approvals[approval_id] = record
        logger.info(
            "Created Approval Request %s for Incident %s (Action: %s, Expires in %ds)",
            approval_id,
            incident_id,
            requested_action,
            timeout_seconds,
        )
        return record

    def get_approval(self, approval_id: str) -> Optional[ApprovalRecord]:
        """Retrieve approval record and update expiration status if needed."""
        record = self._approvals.get(approval_id)
        if record and record.status == ApprovalStatus.PENDING and record.is_expired():
            record.status = ApprovalStatus.EXPIRED
            logger.warning("Approval Request %s has EXPIRED.", approval_id)
        return record

    def get_pending_approvals_for_incident(self, incident_id: str) -> List[ApprovalRecord]:
        """Retrieve all active pending approval requests for an incident."""
        res = []
        for r in self._approvals.values():
            if r.incident_id == incident_id and r.status == ApprovalStatus.PENDING:
                if r.is_expired():
                    r.status = ApprovalStatus.EXPIRED
                else:
                    res.append(r)
        return res

    def grant_approval(
        self,
        approval_id: str,
        approval_token: str,
        approver: str,
        decision_reason: str = "Authorized by administrator",
    ) -> ApprovalRecord:
        """Explicitly authorize a pending action with a single-use token."""
        record = self.get_approval(approval_id)
        if not record:
            raise ApprovalSecurityError(f"Approval record '{approval_id}' does not exist.")

        if record.status == ApprovalStatus.EXPIRED or record.is_expired():
            record.status = ApprovalStatus.EXPIRED
            raise ApprovalSecurityError(f"Approval request '{approval_id}' has expired and cannot be approved.")

        if record.status != ApprovalStatus.PENDING:
            raise ApprovalSecurityError(
                f"Approval request '{approval_id}' is already in state '{record.status.value}' and cannot be re-approved."
            )

        # Constant time token comparison to prevent timing attacks
        if not hmac.compare_digest(record.approval_token, approval_token):
            logger.critical("Security Alert: Invalid approval token provided for %s by %s", approval_id, approver)
            raise ApprovalSecurityError(f"Invalid approval token for request '{approval_id}'.")

        record.status = ApprovalStatus.APPROVED
        record.approver = approver
        record.decision_reason = decision_reason
        record.decision_at = time.time()
        logger.info("Approval GRANTED for %s on %s by %s", record.requested_action, record.incident_id, approver)
        return record

    def reject_approval(
        self,
        approval_id: str,
        approver: str,
        decision_reason: str = "Rejected by administrator",
    ) -> ApprovalRecord:
        """Explicitly reject a pending action."""
        record = self.get_approval(approval_id)
        if not record:
            raise ApprovalSecurityError(f"Approval record '{approval_id}' does not exist.")

        if record.status != ApprovalStatus.PENDING:
            raise ApprovalSecurityError(
                f"Approval request '{approval_id}' is already in state '{record.status.value}' and cannot be rejected."
            )

        record.status = ApprovalStatus.REJECTED
        record.approver = approver
        record.decision_reason = decision_reason
        record.decision_at = time.time()
        logger.warning("Approval REJECTED for %s on %s by %s: %s", record.requested_action, record.incident_id, approver, decision_reason)
        return record

    def is_action_approved(self, incident_id: str, requested_action: str) -> bool:
        """Check if an explicit, non-expired approval exists for an action and incident."""
        for r in self._approvals.values():
            if r.incident_id == incident_id and r.requested_action == requested_action:
                if r.status == ApprovalStatus.APPROVED:
                    return True
        return False
