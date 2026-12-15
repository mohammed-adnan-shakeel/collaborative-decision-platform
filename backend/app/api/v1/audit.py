from uuid import UUID

from fastapi import APIRouter, Depends, Query
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.permissions import Permission
from app.db.session import get_session
from app.dependencies.organization import OrgContext, require_permission
from app.schemas.audit import AuditLogInfo, AuditLogListResponse
from app.services import audit as audit_svc

router = APIRouter(prefix="/organizations/{organization_id}/audit", tags=["audit"])


@router.get("", response_model=AuditLogListResponse)
async def list_audit(
    ctx: OrgContext = Depends(require_permission(Permission.VIEW_AUDIT)),
    session: AsyncSession = Depends(get_session),
    entity_type: str | None = Query(default=None),
    entity_id: UUID | None = Query(default=None),
    action: str | None = Query(default=None),
    actor_id: UUID | None = Query(default=None),
    limit: int = Query(default=50, ge=1, le=200),
    offset: int = Query(default=0, ge=0),
):
    entries, total = await audit_svc.list_audit_logs(
        session, ctx,
        entity_type=entity_type, entity_id=entity_id,
        action=action, actor_id=actor_id,
        limit=limit, offset=offset,
    )
    return AuditLogListResponse(
        entries=[AuditLogInfo.from_model(e) for e in entries],
        total=total, limit=limit, offset=offset,
    )