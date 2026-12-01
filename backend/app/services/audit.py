from __future__ import annotations

from typing import Any

from sqlalchemy.orm import Session

from app.models.audit import AuditLog


class AuditEvent:
    IMAGE_REGISTERED = "IMAGE_REGISTERED"
    IMAGE_REGISTRATION_REJECTED = "IMAGE_REGISTRATION_REJECTED"


def record_event(
    session: Session,
    event_type: str,
    description: str,
    *,
    entity_id: str | None = None,
    details: dict[str, Any] | None = None,
) -> AuditLog:
    """Add an audit entry to the current transaction (the caller commits)."""
    entry = AuditLog(event_type=event_type, entity_id=entity_id, description=description, details=details)
    session.add(entry)
    return entry
