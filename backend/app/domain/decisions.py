"""Centralized lifecycle state machine for decisions.

All status transitions pass through this module. API routes must never
mutate `decision.status` directly.
"""
import logging
import uuid
from datetime import datetime, timezone
from typing import Literal

from sqlalchemy import delete, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.decisions import build_snapshot, snapshot_hash, validate_for_submission
from app.core.errors import AppError
from app.models import Decision, DecisionTag, DecisionVersion
from app.services.audit import record_audit

logger = logging.getLogger(__name__)

Action = Literal["submit", "approve", "reject", "request_changes"]

TRANSITIONS: dict[tuple[str, str], str] = {
    ("draft", "submit"): "in_review",
    ("in_review", "request_changes"): "draft",
    ("in_review", "approve"): "accepted",
    ("in_review", "reject"): "rejected",
}


def get_next_status(current: str, action: str) -> str | None:
    return TRANSITIONS.get((current, action))


async def _load_tags(session: AsyncSession, decision_id: uuid.UUID) -> list[str]:
    rows = (await session.execute(
        select(DecisionTag.tag).where(DecisionTag.decision_id == decision_id)
    )).scalars().all()
    return list(rows)


def _bump_lock(decision: Decision, now: datetime) -> None:
    decision.version_lock += 1
    decision.updated_at = now


async def _create_version_snapshot(
    session: AsyncSession, decision: Decision, actor_id: uuid.UUID,
    change_reason: str, tags: list[str],
) -> DecisionVersion:
    snapshot = build_snapshot(decision, tags)
    version = DecisionVersion(
        decision_id=decision.id,
        version_number=decision.current_version,
        content_snapshot=snapshot,
        content_hash=snapshot_hash(snapshot),
        created_by=actor_id,
        change_reason=change_reason,
    )
    session.add(version)
    return version


async def _would_create_cycle(session: AsyncSession, original_id: uuid.UUID, successor_id: uuid.UUID) -> bool:
    visited: set[uuid.UUID] = set()
    current_id: uuid.UUID | None = original_id
    while current_id and current_id not in visited:
        if current_id == successor_id:
            return True
        visited.add(current_id)
        row = await session.get(Decision, current_id)
        if not row:
            break
        current_id = row.superseded_by_id
    return False


async def _apply_supersede_on_accept(
    session: AsyncSession, successor: Decision, actor_id: uuid.UUID, now: datetime,
) -> None:
    """When a successor is accepted, atomically mark the original as superseded."""
    if not successor.supersedes_decision_id:
        return
    original = await session.get(Decision, successor.supersedes_decision_id)
    if not original:
        raise AppError("supersede_target_missing", "Supersede target not found", status_code=409)
    if original.status != "accepted":
        raise AppError(
            "supersede_target_invalid",
            f"Cannot supersede: target is '{original.status}', not 'accepted'",
            status_code=409,
        )
    if original.superseded_by_id is not None:
        raise AppError("already_superseded", "Target decision is already superseded", status_code=409)
    if await _would_create_cycle(session, original.id, successor.id):
        raise AppError("cycle_detected", "Superseding would create a cycle", status_code=409)

    before = {"status": original.status}
    original.status = "superseded"
    original.superseded_by_id = successor.id
    original.superseded_at = now
    _bump_lock(original, now)
    await record_audit(
        session, entity_type="decision", entity_id=original.id, actor_id=actor_id,
        action="decision.superseded", organization_id=original.organization_id,
        before=before, after={"status": "superseded", "superseded_by": str(successor.id)},
    )


async def apply_transition(
    session: AsyncSession,
    decision: Decision,
    action: Action,
    actor_id: uuid.UUID,
    reason: str | None = None,
) -> None:
    """Apply a lifecycle transition. Caller is responsible for commit()."""
    next_status = get_next_status(decision.status, action)
    if next_status is None:
        raise AppError(
            "invalid_transition",
            f"Cannot '{action}' from status '{decision.status}'",
            status_code=409,
        )

    now = datetime.now(timezone.utc)
    before = {"status": decision.status}
    tags = await _load_tags(session, decision.id)

    if action == "submit":
        validate_for_submission(decision)
        decision.status = "in_review"
        decision.current_version += 1
        decision.submitted_at = now
        await _create_version_snapshot(session, decision, actor_id, "submitted", tags)
    elif action == "approve":
        decision.status = "accepted"
        decision.accepted_at = now
    elif action == "reject":
        decision.status = "rejected"
        decision.rejected_at = now
        decision.rejection_reason = (reason or "").strip() or None
    elif action == "request_changes":
        decision.status = "draft"
        decision.rejection_reason = (reason or "").strip() or None

    _bump_lock(decision, now)

    await record_audit(
        session, entity_type="decision", entity_id=decision.id, actor_id=actor_id,
        action=f"decision.{action}", organization_id=decision.organization_id,
        before=before, after={"status": decision.status, "version": decision.current_version},
    )

    if action == "approve":
        await _apply_supersede_on_accept(session, decision, actor_id, now)