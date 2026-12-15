import secrets
import uuid
from datetime import datetime, timezone

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import get_settings
from app.core.errors import AppError
from app.core.permissions import Permission, can
from app.dependencies.organization import OrgContext
from app.models import Decision, Organization, User
from app.services.audit import record_audit


def _generate_slug() -> str:
    return secrets.token_urlsafe(get_settings().public_slug_bytes)


async def publish_decision(session: AsyncSession, ctx: OrgContext, decision_id: uuid.UUID) -> Decision:
    if not can(ctx.role, Permission.MANAGE_PUBLIC_VISIBILITY, ctx.settings):
        raise AppError("forbidden", "Only owners can manage public visibility", status_code=403)

    decision = (
        await session.execute(select(Decision).where(Decision.id == decision_id).with_for_update())
    ).scalar_one_or_none()
    if (
        not decision
        or decision.organization_id != ctx.organization.id
        or decision.deleted_at is not None
    ):
        raise AppError("not_found", "Decision not found", status_code=404)
    if decision.status not in ("accepted", "superseded"):
        raise AppError(
            "not_accepted", "Only accepted or superseded decisions can be made public",
            status_code=409,
        )
    if decision.is_public:
        raise AppError("already_public", "Decision is already public", status_code=409)

    now = datetime.now(timezone.utc)
    if not decision.public_slug:
        decision.public_slug = _generate_slug()
    decision.is_public = True
    decision.published_at = now
    decision.revoked_at = None

    await record_audit(
        session, entity_type="decision", entity_id=decision.id,
        actor_id=ctx.user.id, action="decision.published",
        organization_id=ctx.organization.id,
        after={"public_slug": decision.public_slug},
    )
    await session.commit()
    return decision


async def revoke_public(session: AsyncSession, ctx: OrgContext, decision_id: uuid.UUID) -> Decision:
    if not can(ctx.role, Permission.MANAGE_PUBLIC_VISIBILITY, ctx.settings):
        raise AppError("forbidden", "Only owners can manage public visibility", status_code=403)

    decision = (
        await session.execute(select(Decision).where(Decision.id == decision_id).with_for_update())
    ).scalar_one_or_none()
    if (
        not decision
        or decision.organization_id != ctx.organization.id
        or decision.deleted_at is not None
    ):
        raise AppError("not_found", "Decision not found", status_code=404)
    if not decision.is_public:
        raise AppError("not_public", "Decision is not public", status_code=409)

    decision.is_public = False
    decision.revoked_at = datetime.now(timezone.utc)

    await record_audit(
        session, entity_type="decision", entity_id=decision.id,
        actor_id=ctx.user.id, action="decision.publicity_revoked",
        organization_id=ctx.organization.id,
    )
    await session.commit()
    return decision


async def get_public_decision(
    session: AsyncSession, public_slug: str,
) -> tuple[Decision, Organization, User, Decision | None, list[str]]:
    """Returns (decision, org, author, successor_if_public, tags).

    Raises 404 for: unknown slug, revoked, deleted, org not active.
    Never leaks private data.
    """
    decision = (
        await session.execute(
            select(Decision).where(
                Decision.public_slug == public_slug,
                Decision.is_public.is_(True),
                Decision.deleted_at.is_(None),
            )
        )
    ).scalar_one_or_none()
    if not decision:
        raise AppError("not_found", "Decision not found", status_code=404)

    org = await session.get(Organization, decision.organization_id)
    if not org or org.deleted_at is not None or org.status != "active":
        raise AppError("not_found", "Decision not found", status_code=404)

    author = await session.get(User, decision.author_id)
    if not author:
        raise AppError("not_found", "Decision not found", status_code=404)

    successor: Decision | None = None
    if decision.superseded_by_id:
        succ = await session.get(Decision, decision.superseded_by_id)
        if succ and succ.is_public and succ.deleted_at is None and succ.public_slug:
            successor = succ

    from app.models import DecisionTag
    tags = list(
        (await session.execute(
            select(DecisionTag.tag).where(DecisionTag.decision_id == decision.id).order_by(DecisionTag.tag)
        )).scalars().all()
    )
    return decision, org, author, successor, tags