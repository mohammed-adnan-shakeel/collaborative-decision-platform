import json
from datetime import datetime, timezone

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import get_settings
from app.core.errors import AppError
from app.core.permissions import Permission, can
from app.dependencies.organization import OrgContext
from app.models import Decision, DecisionTag, DecisionVersion, User


def _fmt_iso(dt: datetime | None) -> str:
    if not dt:
        return ""
    return dt.astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


async def _load_decision_for_export(
    session: AsyncSession, ctx: OrgContext, decision_id,
) -> tuple[Decision, list[str], list[DecisionVersion], User | None]:
    if not can(ctx.role, Permission.VIEW_DECISIONS, ctx.settings):
        raise AppError("forbidden", "Permission denied", status_code=403)

    decision = await session.get(Decision, decision_id)
    if (
        not decision
        or decision.organization_id != ctx.organization.id
        or decision.deleted_at is not None
    ):
        raise AppError("not_found", "Decision not found", status_code=404)

    tags = list(
        (await session.execute(
            select(DecisionTag.tag).where(DecisionTag.decision_id == decision.id).order_by(DecisionTag.tag)
        )).scalars().all()
    )
    versions = list(
        (await session.execute(
            select(DecisionVersion)
            .where(DecisionVersion.decision_id == decision.id)
            .order_by(DecisionVersion.version_number.desc())
        )).scalars().all()
    )
    author = await session.get(User, decision.author_id)
    return decision, tags, versions, author


def _render_markdown(decision: Decision, tags: list[str], author: User | None) -> str:
    seq = f"DEC-{decision.sequence_num:04d}"
    lines = [
        f"# [{seq}] {decision.title}",
        "",
        f"**Status:** {decision.status}",
        f"**Impact:** {decision.impact}",
        f"**Author:** {author.full_name if author else decision.author_id}",
        f"**Created:** {_fmt_iso(decision.created_at)}",
    ]
    if decision.submitted_at:
        lines.append(f"**Submitted:** {_fmt_iso(decision.submitted_at)}")
    if decision.accepted_at:
        lines.append(f"**Accepted:** {_fmt_iso(decision.accepted_at)}")
    if decision.rejected_at:
        lines.append(f"**Rejected:** {_fmt_iso(decision.rejected_at)}")
    if decision.superseded_at:
        lines.append(f"**Superseded:** {_fmt_iso(decision.superseded_at)}")
    if tags:
        lines.append(f"**Tags:** {', '.join(f'`{t}`' for t in tags)}")
    lines.append("")
    lines.append("---")
    lines.append("")
    lines.extend([
        "## Context", "", decision.context_md or "_(empty)_", "",
        "## Options Considered", "", decision.options_md or "_(empty)_", "",
        "## Decision", "", decision.decision_md or "_(empty)_", "",
        "## Consequences", "", decision.consequences_md or "_(empty)_", "",
    ])
    if decision.rejection_reason:
        lines.extend(["## Rejection Reason", "", decision.rejection_reason, ""])
    return "\n".join(lines)


async def export_markdown(
    session: AsyncSession, ctx: OrgContext, decision_id,
) -> tuple[str, str]:
    decision, tags, _, author = await _load_decision_for_export(session, ctx, decision_id)
    filename = f"DEC-{decision.sequence_num:04d}-{decision.id.hex[:8]}.md"
    return _render_markdown(decision, tags, author), filename


async def export_json(
    session: AsyncSession, ctx: OrgContext, decision_id,
) -> tuple[str, str]:
    decision, tags, versions, author = await _load_decision_for_export(session, ctx, decision_id)

    payload = {
        "schema_version": get_settings().export_schema_version,
        "exported_at": _fmt_iso(datetime.now(timezone.utc)),
        "decision": {
            "id": str(decision.id),
            "organization_id": str(decision.organization_id),
            "sequence_num": decision.sequence_num,
            "title": decision.title,
            "status": decision.status,
            "impact": decision.impact,
            "context_md": decision.context_md,
            "options_md": decision.options_md,
            "decision_md": decision.decision_md,
            "consequences_md": decision.consequences_md,
            "tags": tags,
            "author_id": str(decision.author_id),
            "author_name": author.full_name if author else None,
            "current_version": decision.current_version,
            "is_public": decision.is_public,
            "public_slug": decision.public_slug,
            "supersedes_decision_id": (
                str(decision.supersedes_decision_id) if decision.supersedes_decision_id else None
            ),
            "superseded_by_id": (
                str(decision.superseded_by_id) if decision.superseded_by_id else None
            ),
            "rejection_reason": decision.rejection_reason,
            "created_at": _fmt_iso(decision.created_at),
            "updated_at": _fmt_iso(decision.updated_at),
            "submitted_at": _fmt_iso(decision.submitted_at) or None,
            "accepted_at": _fmt_iso(decision.accepted_at) or None,
            "rejected_at": _fmt_iso(decision.rejected_at) or None,
            "superseded_at": _fmt_iso(decision.superseded_at) or None,
        },
        "versions": [
            {
                "version_number": v.version_number,
                "content_snapshot": v.content_snapshot,
                "content_hash": v.content_hash,
                "created_by": str(v.created_by) if v.created_by else None,
                "change_reason": v.change_reason,
                "created_at": _fmt_iso(v.created_at),
            }
            for v in versions
        ],
    }
    filename = f"DEC-{decision.sequence_num:04d}-{decision.id.hex[:8]}.json"
    return json.dumps(payload, indent=2, sort_keys=False), filename