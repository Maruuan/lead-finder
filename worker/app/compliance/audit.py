"""Append-only audit log (the table rejects UPDATE/DELETE at the database level)."""

from typing import Any

from sqlalchemy.orm import Session

from app.models_menes import AuditLog


def audit(s: Session, *, actor: str, action: str, entity: str, entity_id: object = None,
          before: dict[str, Any] | None = None, after: dict[str, Any] | None = None) -> None:
    s.add(AuditLog(actor=actor, action=action, entity=entity,
                   entity_id=None if entity_id is None else str(entity_id), before=before, after=after))
