from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.correlation import get_correlation_id
from app.dependencies.organization import OrgContext
from app.models import AuditLog


async def record_audit(
    session: AsyncSession,
    *,
    entity_type: str,
    action: str,
    actor_id=None,
    organization_id=None,
    entity_id=None,
    before: dict | None = None,
    after: dict | None = None,
    ip_hash: str | None = None,
) -> None:
    session.add(
        AuditLog(
            organization_id=organization_id,
            actor_id=actor_id,
            entity_type=entity_type,
            entity_id=entity_id,
            action=action,
            before_json=before,
            after_json=after,
            correlation_id=get_correlation_id(),
            ip_hash=ip_hash,
        )
    )


async def list_audit_logs(
    session: AsyncSession,
    ctx: OrgContext,
    *,
    entity_type: str | None = None,
    entity_id=None,
    action: str | None = None,
    actor_id=None,
    limit: int = 50,
    offset: int = 0,
) -> tuple[list[AuditLog], int]:
    """Org-scoped audit listing. Never leaks records from other organizations."""
    base = select(AuditLog).where(AuditLog.organization_id == ctx.organization.id)
    if entity_type:
        base = base.where(AuditLog.entity_type == entity_type)
    if entity_id:
        base = base.where(AuditLog.entity_id == entity_id)
    if action:
        base = base.where(AuditLog.action == action)
    if actor_id:
        base = base.where(AuditLog.actor_id == actor_id)

    total = (
        await session.execute(select(func.count()).select_from(base.subquery()))
    ).scalar_one()
    rows = (
        await session.execute(
            base.order_by(AuditLog.created_at.desc()).limit(limit).offset(offset)
        )
    ).scalars().all()
    return list(rows), int(total)