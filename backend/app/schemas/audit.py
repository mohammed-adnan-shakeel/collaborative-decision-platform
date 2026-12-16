from datetime import datetime
from typing import Any
from uuid import UUID

from pydantic import BaseModel


class AuditLogInfo(BaseModel):
    id: UUID
    organization_id: UUID | None
    actor_id: UUID | None
    entity_type: str
    entity_id: UUID | None
    action: str
    before_json: dict[str, Any] | None
    after_json: dict[str, Any] | None
    correlation_id: str | None
    created_at: datetime

    @classmethod
    def from_model(cls, entry) -> "AuditLogInfo":
        return cls(
            id=entry.id,
            organization_id=entry.organization_id,
            actor_id=entry.actor_id,
            entity_type=entry.entity_type,
            entity_id=entry.entity_id,
            action=entry.action,
            before_json=entry.before_json,
            after_json=entry.after_json,
            correlation_id=entry.correlation_id,
            created_at=entry.created_at,
        )


class AuditLogListResponse(BaseModel):
    entries: list[AuditLogInfo]
    total: int
    limit: int
    offset: int