import logging
import uuid
from datetime import datetime, timezone

from sqlalchemy import delete, func, select, text, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import get_settings
from app.core.decisions import validate_body_size, validate_tags
from app.core.errors import AppError
from app.core.permissions import Permission, can
from app.domain.decisions import apply_transition
from app.dependencies.organization import OrgContext
from app.models import (
    Decision, DecisionTag, DecisionVersion, Organization, OrganizationSettings, User,
)
from app.services.audit import record_audit

logger = logging.getLogger(__name__)

IMPACT_LEVELS = {"low", "medium", "high", "critical"}


async def _decision_quota(session: AsyncSession, settings: OrganizationSettings) -> int:
    overrides = settings.quota_overrides or {}
    return int(overrides.get("decisions", get_settings().decision_quota_per_org))


async def _next_sequence_num(session: AsyncSession, organization_id: uuid.UUID) -> int:
    """Atomic per-org sequence allocation via organization_settings.next_decision_seq."""
    result = await session.execute(
        text(
            "INSERT INTO organization_settings (organization_id, next_decision_seq) "
            "VALUES (:oid, 2) "
            "ON CONFLICT (organization_id) DO UPDATE "
            "SET next_decision_seq = organization_settings.next_decision_seq + 1 "
            "RETURNING next_decision_seq - 1"
        ),
        {"oid": organization_id},
    )
    return int(result.scalar_one())


async def _load_tags(session: AsyncSession, decision_id: uuid.UUID) -> list[str]:
    rows = (await session.execute(
        select(DecisionTag.tag).where(DecisionTag.decision_id == decision_id).order_by(DecisionTag.tag)
    )).scalars().all()
    return list(rows)


async def _replace_tags(session: AsyncSession, decision_id: uuid.UUID, tags: list[str]) -> None:
    await session.execute(delete(DecisionTag).where(DecisionTag.decision_id == decision_id))
    for tag in tags:
        session.add(DecisionTag(decision_id=decision_id, tag=tag))


async def _validate_supersede_target(
    session: AsyncSession, organization_id: uuid.UUID, target_id: uuid.UUID,
) -> Decision:
    target = await session.get(Decision, target_id)
    if not target or target.deleted_at:
        raise AppError("not_found", "Supersede target not found", status_code=404)
    if target.organization_id != organization_id:
        raise AppError("not_found", "Supersede target not found", status_code=404)
    if target.status != "accepted":
        raise AppError(
            "invalid_supersede_target",
            f"Only accepted decisions can be superseded (target is '{target.status}')",
            status_code=400,
        )
    if target.superseded_by_id is not None:
        raise AppError("already_superseded", "Target decision is already superseded", status_code=400)
    return target


async def create_decision(
    session: AsyncSession, ctx: OrgContext, payload,
) -> tuple[Decision, list[str]]:
    if not can(ctx.role, Permission.CREATE_DECISION, ctx.settings):
        raise AppError("forbidden", "Permission denied", status_code=403)

    validate_body_size(
        payload.title, payload.context_md, payload.options_md,
        payload.decision_md, payload.consequences_md,
    )
    if payload.impact not in IMPACT_LEVELS:
        raise AppError("invalid_impact", "Invalid impact level", status_code=400)
    tags = validate_tags(payload.tags)

    # Serialize quota check per org
    await session.execute(
        text("SELECT id FROM organizations WHERE id=:oid FOR UPDATE"), {"oid": ctx.organization.id}
    )
    active_count = (
        await session.execute(
            select(func.count(Decision.id)).where(
                Decision.organization_id == ctx.organization.id,
                Decision.deleted_at.is_(None),
            )
        )
    ).scalar_one()
    quota = await _decision_quota(session, ctx.settings)
    if active_count >= quota:
        raise AppError("quota_exceeded", "Decision quota reached for this organization", status_code=409)

    if payload.supersedes_decision_id is not None:
        await _validate_supersede_target(
            session, ctx.organization.id, payload.supersedes_decision_id
        )

    seq = await _next_sequence_num(session, ctx.organization.id)
    decision = Decision(
        organization_id=ctx.organization.id,
        sequence_num=seq,
        title=payload.title.strip(),
        status="draft",
        impact=payload.impact,
        context_md=payload.context_md or "",
        options_md=payload.options_md or "",
        decision_md=payload.decision_md or "",
        consequences_md=payload.consequences_md or "",
        author_id=ctx.user.id,
        supersedes_decision_id=payload.supersedes_decision_id,
    )
    session.add(decision)
    await session.flush()
    await _replace_tags(session, decision.id, tags)
    await record_audit(
        session, entity_type="decision", entity_id=decision.id, actor_id=ctx.user.id,
        action="decision.created", organization_id=ctx.organization.id,
        after={"sequence_num": seq, "title": decision.title, "impact": decision.impact},
    )
    await session.commit()
    return decision, tags


async def get_decision(
    session: AsyncSession, ctx: OrgContext, decision_id: uuid.UUID,
) -> tuple[Decision, list[str]]:
    decision = await session.get(Decision, decision_id)
    if (
        not decision
        or decision.organization_id != ctx.organization.id
        or decision.deleted_at is not None
    ):
        raise AppError("not_found", "Decision not found", status_code=404)
    return decision, await _load_tags(session, decision.id)


async def update_draft(
    session: AsyncSession, ctx: OrgContext, decision_id: uuid.UUID, payload,
) -> tuple[Decision, list[str]]:
    # Row-level lock to serialize concurrent edits; version_lock check ensures
    # optimistic concurrency even under concurrent requests from different instances.
    decision = (
        await session.execute(
            select(Decision)
            .where(Decision.id == decision_id)
            .with_for_update()
        )
    ).scalar_one_or_none()
    if (
        not decision
        or decision.organization_id != ctx.organization.id
        or decision.deleted_at is not None
    ):
        raise AppError("not_found", "Decision not found", status_code=404)

    if decision.status != "draft":
        raise AppError(
            "invalid_state",
            f"Only drafts can be edited (current status: '{decision.status}')",
            status_code=409,
        )

    is_author = decision.author_id == ctx.user.id
    if not is_author and not can(ctx.role, Permission.EDIT_OTHERS_DRAFT, ctx.settings):
        raise AppError("forbidden", "You cannot edit this draft", status_code=403)

    if decision.version_lock != payload.expected_version:
        raise AppError(
            "version_conflict",
            "Decision was modified by another operation. Refresh and retry.",
            status_code=409,
            details={"current_version_lock": decision.version_lock},
        )

    before = {
        "title": decision.title, "impact": decision.impact,
        "version_lock": decision.version_lock,
    }

    new_title = payload.title if payload.title is not None else decision.title
    new_context = payload.context_md if payload.context_md is not None else decision.context_md
    new_options = payload.options_md if payload.options_md is not None else decision.options_md
    new_decision = payload.decision_md if payload.decision_md is not None else decision.decision_md
    new_consequences = (
        payload.consequences_md if payload.consequences_md is not None else decision.consequences_md
    )

    validate_body_size(new_title, new_context, new_options, new_decision, new_consequences)

    if payload.impact is not None and payload.impact not in IMPACT_LEVELS:
        raise AppError("invalid_impact", "Invalid impact level", status_code=400)

    decision.title = new_title.strip() if new_title else new_title
    decision.context_md = new_context
    decision.options_md = new_options
    decision.decision_md = new_decision
    decision.consequences_md = new_consequences
    if payload.impact is not None:
        decision.impact = payload.impact

    if payload.tags is not None:
        tags = validate_tags(payload.tags)
        await _replace_tags(session, decision.id, tags)
    else:
        tags = await _load_tags(session, decision.id)

    now = datetime.now(timezone.utc)
    decision.version_lock += 1
    decision.updated_at = now

    await record_audit(
        session, entity_type="decision", entity_id=decision.id, actor_id=ctx.user.id,
        action="decision.updated", organization_id=ctx.organization.id,
        before=before,
        after={"title": decision.title, "impact": decision.impact, "version_lock": decision.version_lock},
    )
    await session.commit()
    return decision, tags


async def soft_delete_draft(
    session: AsyncSession, ctx: OrgContext, decision_id: uuid.UUID,
) -> None:
    decision = (
        await session.execute(select(Decision).where(Decision.id == decision_id).with_for_update())
    ).scalar_one_or_none()
    if (
        not decision
        or decision.organization_id != ctx.organization.id
        or decision.deleted_at is not None
    ):
        raise AppError("not_found", "Decision not found", status_code=404)
    if decision.status != "draft":
        raise AppError("invalid_state", "Only drafts can be deleted", status_code=409)
    is_author = decision.author_id == ctx.user.id
    if not is_author and not can(ctx.role, Permission.EDIT_OTHERS_DRAFT, ctx.settings):
        raise AppError("forbidden", "You cannot delete this draft", status_code=403)

    now = datetime.now(timezone.utc)
    decision.deleted_at = now
    decision.version_lock += 1
    decision.updated_at = now
    await record_audit(
        session, entity_type="decision", entity_id=decision.id, actor_id=ctx.user.id,
        action="decision.soft_deleted", organization_id=ctx.organization.id,
    )
    await session.commit()


async def submit_decision(
    session: AsyncSession, ctx: OrgContext, decision_id: uuid.UUID,
) -> tuple[Decision, list[str]]:
    decision = (
        await session.execute(select(Decision).where(Decision.id == decision_id).with_for_update())
    ).scalar_one_or_none()
    if (
        not decision
        or decision.organization_id != ctx.organization.id
        or decision.deleted_at is not None
    ):
        raise AppError("not_found", "Decision not found", status_code=404)
    if decision.status != "draft":
        raise AppError("invalid_transition", "Only drafts can be submitted", status_code=409)

    is_author = decision.author_id == ctx.user.id
    if not is_author and not can(ctx.role, Permission.EDIT_OTHERS_DRAFT, ctx.settings):
        raise AppError("forbidden", "Only the author (or an authorized owner) can submit", status_code=403)

    # Re-validate supersede target if applicable (may have changed since create)
    if decision.supersedes_decision_id is not None:
        await _validate_supersede_target(
            session, ctx.organization.id, decision.supersedes_decision_id
        )

    await apply_transition(session, decision, "submit", ctx.user.id)
    tags = await _load_tags(session, decision.id)
    await session.commit()
    return decision, tags


async def list_decisions(
    session: AsyncSession, ctx: OrgContext,
    *,
    status_filter: str | None = None,
    impact_filter: str | None = None,
    tag_filter: str | None = None,
    author_filter: uuid.UUID | None = None,
    sort: str = "created_at_desc",
    limit: int = 20,
    offset: int = 0,
) -> tuple[list[tuple[Decision, list[str]]], int]:
    base = select(Decision).where(
        Decision.organization_id == ctx.organization.id,
        Decision.deleted_at.is_(None),
    )
    if status_filter:
        if status_filter not in {"draft", "in_review", "accepted", "rejected", "superseded"}:
            raise AppError("invalid_filter", "Invalid status filter", status_code=400)
        base = base.where(Decision.status == status_filter)
    if impact_filter:
        if impact_filter not in IMPACT_LEVELS:
            raise AppError("invalid_filter", "Invalid impact filter", status_code=400)
        base = base.where(Decision.impact == impact_filter)
    if tag_filter:
        base = base.where(
            Decision.id.in_(
                select(DecisionTag.decision_id).where(DecisionTag.tag == tag_filter.strip().lower())
            )
        )
    if author_filter:
        base = base.where(Decision.author_id == author_filter)

    sort_map = {
        "created_at_desc": Decision.created_at.desc(),
        "created_at_asc": Decision.created_at.asc(),
        "updated_at_desc": Decision.updated_at.desc(),
        "updated_at_asc": Decision.updated_at.asc(),
        "sequence_num_asc": Decision.sequence_num.asc(),
        "sequence_num_desc": Decision.sequence_num.desc(),
        "title_asc": Decision.title.asc(),
        "title_desc": Decision.title.desc(),
    }
    if sort not in sort_map:
        raise AppError("invalid_sort", f"Unsupported sort: {sort}", status_code=400)

    total = (
        await session.execute(select(func.count()).select_from(base.subquery()))
    ).scalar_one()
    rows = (
        await session.execute(base.order_by(sort_map[sort]).limit(limit).offset(offset))
    ).scalars().all()

    result: list[tuple[Decision, list[str]]] = []
    for d in rows:
        result.append((d, await _load_tags(session, d.id)))
    return result, int(total)


async def list_versions(
    session: AsyncSession, ctx: OrgContext, decision_id: uuid.UUID,
) -> list[DecisionVersion]:
    decision = await session.get(Decision, decision_id)
    if (
        not decision
        or decision.organization_id != ctx.organization.id
        or decision.deleted_at is not None
    ):
        raise AppError("not_found", "Decision not found", status_code=404)
    rows = (
        await session.execute(
            select(DecisionVersion)
            .where(DecisionVersion.decision_id == decision_id)
            .order_by(DecisionVersion.version_number.desc())
        )
    ).scalars().all()
    return list(rows)


async def get_version(
    session: AsyncSession, ctx: OrgContext, decision_id: uuid.UUID, version_number: int,
) -> DecisionVersion:
    decision = await session.get(Decision, decision_id)
    if (
        not decision
        or decision.organization_id != ctx.organization.id
        or decision.deleted_at is not None
    ):
        raise AppError("not_found", "Decision not found", status_code=404)
    version = (
        await session.execute(
            select(DecisionVersion).where(
                DecisionVersion.decision_id == decision_id,
                DecisionVersion.version_number == version_number,
            )
        )
    ).scalar_one_or_none()
    if not version:
        raise AppError("not_found", "Version not found", status_code=404)
    return version