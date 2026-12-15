import uuid
from datetime import datetime, timezone

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import get_settings
from app.core.errors import AppError
from app.core.permissions import Permission, Role, can
from app.dependencies.organization import OrgContext
from app.models import Decision, DecisionComment, User
from app.services.audit import record_audit


async def _load_decision(session: AsyncSession, ctx: OrgContext, decision_id: uuid.UUID) -> Decision:
    decision = await session.get(Decision, decision_id)
    if (
        not decision
        or decision.organization_id != ctx.organization.id
        or decision.deleted_at is not None
    ):
        raise AppError("not_found", "Decision not found", status_code=404)
    return decision


async def create_comment(
    session: AsyncSession, ctx: OrgContext, decision_id: uuid.UUID,
    body: str, parent_comment_id: uuid.UUID | None,
) -> DecisionComment:
    if not can(ctx.role, Permission.COMMENT, ctx.settings):
        raise AppError("forbidden", "Your role cannot comment", status_code=403)

    decision = await _load_decision(session, ctx, decision_id)

    body_clean = (body or "").strip()
    if not body_clean:
        raise AppError("empty_body", "Comment body cannot be empty", status_code=400)
    if len(body_clean) > get_settings().comment_body_max_chars:
        raise AppError(
            "comment_too_long",
            f"Comment exceeds {get_settings().comment_body_max_chars} characters",
            status_code=400,
        )

    if parent_comment_id is not None:
        parent = await session.get(DecisionComment, parent_comment_id)
        if not parent or parent.decision_id != decision.id:
            raise AppError(
                "invalid_parent", "Parent comment does not belong to this decision",
                status_code=400,
            )

    comment = DecisionComment(
        decision_id=decision.id,
        parent_comment_id=parent_comment_id,
        author_id=ctx.user.id,
        body=body_clean,
    )
    session.add(comment)
    await session.flush()
    await record_audit(
        session, entity_type="decision_comment", entity_id=comment.id,
        actor_id=ctx.user.id, action="comment.created",
        organization_id=ctx.organization.id,
        after={"decision_id": str(decision.id), "parent_comment_id": str(parent_comment_id) if parent_comment_id else None},
    )
    await session.commit()
    return comment


async def list_comments(
    session: AsyncSession, ctx: OrgContext, decision_id: uuid.UUID,
) -> list[tuple[DecisionComment, User]]:
    await _load_decision(session, ctx, decision_id)
    rows = (
        await session.execute(
            select(DecisionComment, User)
            .join(User, User.id == DecisionComment.author_id)
            .where(DecisionComment.decision_id == decision_id)
            .order_by(DecisionComment.created_at.asc())
        )
    ).all()
    return [(c, u) for c, u in rows]


async def update_comment(
    session: AsyncSession, ctx: OrgContext, decision_id: uuid.UUID,
    comment_id: uuid.UUID, new_body: str,
) -> DecisionComment:
    await _load_decision(session, ctx, decision_id)
    comment = await session.get(DecisionComment, comment_id)
    if not comment or comment.decision_id != decision_id or comment.deleted_at is not None:
        raise AppError("not_found", "Comment not found", status_code=404)
    if comment.author_id != ctx.user.id:
        raise AppError("forbidden", "Only the author can edit a comment", status_code=403)

    body_clean = (new_body or "").strip()
    if not body_clean:
        raise AppError("empty_body", "Comment body cannot be empty", status_code=400)
    if len(body_clean) > get_settings().comment_body_max_chars:
        raise AppError("comment_too_long", "Comment too long", status_code=400)

    before = {"body": comment.body}
    comment.body = body_clean
    comment.updated_at = datetime.now(timezone.utc)
    await record_audit(
        session, entity_type="decision_comment", entity_id=comment.id,
        actor_id=ctx.user.id, action="comment.edited",
        organization_id=ctx.organization.id, before=before, after={"body": comment.body},
    )
    await session.commit()
    return comment


async def delete_comment(
    session: AsyncSession, ctx: OrgContext, decision_id: uuid.UUID, comment_id: uuid.UUID,
) -> None:
    await _load_decision(session, ctx, decision_id)
    comment = await session.get(DecisionComment, comment_id)
    if not comment or comment.decision_id != decision_id or comment.deleted_at is not None:
        raise AppError("not_found", "Comment not found", status_code=404)
    # Author or owner may delete
    if comment.author_id != ctx.user.id and ctx.role != Role.OWNER:
        raise AppError("forbidden", "Only the author or an owner can delete a comment", status_code=403)

    now = datetime.now(timezone.utc)
    comment.deleted_at = now
    comment.deleted_by = ctx.user.id
    await record_audit(
        session, entity_type="decision_comment", entity_id=comment.id,
        actor_id=ctx.user.id, action="comment.deleted",
        organization_id=ctx.organization.id,
    )
    await session.commit()