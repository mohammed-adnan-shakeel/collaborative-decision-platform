"""Formal review workflow.

The review submission is a single atomic transaction:

    lock decision → validate permissions → enforce separation of duties →
    verify state and reviewed version → insert review → apply lifecycle
    transition → insert audit → commit.

All errors raised from this service occur before any change is committed.
"""

import uuid

from sqlalchemy import select
from sqlalchemy import select as sa_select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.errors import AppError
from app.core.permissions import Permission, can
from app.dependencies.organization import OrgContext
from app.domain.decisions import apply_transition
from app.models import Decision, DecisionReview, DecisionTag
from app.services.audit import record_audit

VERDICT_TO_ACTION = {
    "approve": "approve",
    "reject": "reject",
    "request_changes": "request_changes",
}
COMMENT_REQUIRED_VERDICTS = frozenset({"reject", "request_changes"})


async def _load_tags(session: AsyncSession, decision_id: uuid.UUID) -> list[str]:
    return list(
        (await session.execute(
            sa_select(DecisionTag.tag).where(DecisionTag.decision_id == decision_id).order_by(DecisionTag.tag)
        )).scalars().all()
    )


async def submit_review(
    session: AsyncSession, ctx: OrgContext, decision_id: uuid.UUID, payload,
) -> tuple[DecisionReview, Decision, list[str]]:
    # 1. Lock decision row
    decision = (
        await session.execute(
            sa_select(Decision).where(Decision.id == decision_id).with_for_update()
        )
    ).scalar_one_or_none()
    if (
        not decision
        or decision.organization_id != ctx.organization.id
        or decision.deleted_at is not None
    ):
        raise AppError("not_found", "Decision not found", status_code=404)

    # 2. Reviewer permission
    if not can(ctx.role, Permission.REVIEW_DECISION, ctx.settings):
        raise AppError(
            "forbidden", "Only owners and reviewers can formally review", status_code=403
        )

    # 3. Separation of duties (author cannot approve/reject own proposal)
    if decision.author_id == ctx.user.id:
        raise AppError(
            "self_review",
            "Authors cannot approve, reject, or request changes on their own proposals",
            status_code=403,
        )

    # 4. State must be in_review
    if decision.status != "in_review":
        raise AppError(
            "invalid_state",
            f"Only decisions in review can be reviewed (current: '{decision.status}')",
            status_code=409,
        )

    # 5. Reviewed version must equal current submitted version
    if payload.decision_version != decision.current_version:
        raise AppError(
            "version_mismatch",
            (
                f"Reviewed version {payload.decision_version} does not match "
                f"current submitted version {decision.current_version}"
            ),
            status_code=409,
            details={"current_version": decision.current_version},
        )

    # 6. Comment required for reject / request_changes
    if payload.verdict in COMMENT_REQUIRED_VERDICTS and not (payload.comment or "").strip():
        raise AppError(
            "comment_required",
            f"A comment is required for verdict '{payload.verdict}'",
            status_code=400,
        )

    # 7. Duplicate prevention (same reviewer, same version)
    existing = (
        await session.execute(
            select(DecisionReview).where(
                DecisionReview.decision_id == decision.id,
                DecisionReview.decision_version == payload.decision_version,
                DecisionReview.reviewer_id == ctx.user.id,
            )
        )
    ).scalar_one_or_none()
    if existing:
        raise AppError(
            "duplicate_review",
            "You have already reviewed this version of this decision",
            status_code=409,
        )

    # 8. Insert review record
    comment_value = (payload.comment or "").strip() or None
    review = DecisionReview(
        decision_id=decision.id,
        decision_version=payload.decision_version,
        reviewer_id=ctx.user.id,
        verdict=payload.verdict,
        comment=comment_value,
    )
    session.add(review)
    await session.flush()

    # 9. Audit: review submission (distinct from transition audit below)
    await record_audit(
        session,
        entity_type="decision_review",
        entity_id=review.id,
        actor_id=ctx.user.id,
        action="review.submitted",
        organization_id=ctx.organization.id,
        after={
            "decision_id": str(decision.id),
            "verdict": payload.verdict,
            "decision_version": payload.decision_version,
        },
    )

    # 10. Apply lifecycle transition (single domain service)
    await apply_transition(
        session, decision, VERDICT_TO_ACTION[payload.verdict],
        ctx.user.id, payload.comment,
    )

    # 11. Commit atomically
    await session.commit()
    tags = await _load_tags(session, decision.id)
    return review, decision, tags


async def list_reviews_for_decision(
    session: AsyncSession, ctx: OrgContext, decision_id: uuid.UUID,
) -> list[DecisionReview]:
    decision = await session.get(Decision, decision_id)
    if (
        not decision
        or decision.organization_id != ctx.organization.id
        or decision.deleted_at is not None
    ):
        raise AppError("not_found", "Decision not found", status_code=404)
    rows = (
        await session.execute(
            select(DecisionReview)
            .where(DecisionReview.decision_id == decision_id)
            .order_by(DecisionReview.created_at.asc())
        )
    ).scalars().all()
    return list(rows)


async def list_my_reviews(session: AsyncSession, ctx: OrgContext) -> list[DecisionReview]:
    rows = (
        await session.execute(
            select(DecisionReview)
            .join(Decision, Decision.id == DecisionReview.decision_id)
            .where(
                Decision.organization_id == ctx.organization.id,
                DecisionReview.reviewer_id == ctx.user.id,
            )
            .order_by(DecisionReview.created_at.desc())
        )
    ).scalars().all()
    return list(rows)


async def list_queue(
    session: AsyncSession, ctx: OrgContext,
) -> list[tuple[Decision, list[str], DecisionReview | None]]:
    decisions = (
        await session.execute(
            select(Decision)
            .where(
                Decision.organization_id == ctx.organization.id,
                Decision.deleted_at.is_(None),
                Decision.status == "in_review",
                Decision.author_id != ctx.user.id,
            )
            .order_by(Decision.submitted_at.asc())
        )
    ).scalars().all()

    if not decisions:
        return []

    ids = [d.id for d in decisions]
    tags_map = await _batch_tags(session, ids)

    # One query for the current user's verdicts across all queued decisions
    my_reviews = (
        await session.execute(
            select(DecisionReview).where(
                DecisionReview.decision_id.in_(ids),
                DecisionReview.reviewer_id == ctx.user.id,
            )
        )
    ).scalars().all()
    latest_by_decision: dict[uuid.UUID, DecisionReview] = {}
    for r in my_reviews:
        d = next((x for x in decisions if x.id == r.decision_id), None)
        if d and r.decision_version == d.current_version:
            latest_by_decision[r.decision_id] = r

    return [
        (d, tags_map.get(d.id, []), latest_by_decision.get(d.id))
        for d in decisions
    ]

async def _batch_tags(session: AsyncSession, decision_ids: list[uuid.UUID]) -> dict[uuid.UUID, list[str]]:
    if not decision_ids:
        return {}
    rows = (
        await session.execute(
            sa_select(DecisionTag.decision_id, DecisionTag.tag).where(
                DecisionTag.decision_id.in_(decision_ids)
            )
        )
    ).all()
    out: dict[uuid.UUID, list[str]] = {d: [] for d in decision_ids}
    for did, tag in rows:
        out[did].append(tag)
    for v in out.values():
        v.sort()
    return out