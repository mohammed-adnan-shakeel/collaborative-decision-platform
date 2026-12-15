import uuid

from sqlalchemy import func, select, text
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.errors import AppError
from app.dependencies.organization import OrgContext
from app.models import Decision, DecisionTag


VALID_STATUSES = {"draft", "in_review", "accepted", "rejected", "superseded"}
VALID_IMPACTS = {"low", "medium", "high", "critical"}
VALID_SORTS = {
    "relevance", "created_at_desc", "created_at_asc",
    "updated_at_desc", "updated_at_asc",
    "sequence_num_asc", "sequence_num_desc",
    "title_asc", "title_desc",
}


async def search_decisions(
    session: AsyncSession, ctx: OrgContext, query: str, *,
    status_filter: str | None = None,
    impact_filter: str | None = None,
    tag_filter: str | None = None,
    author_filter: uuid.UUID | None = None,
    sort: str = "relevance",
    limit: int = 20, offset: int = 0,
) -> tuple[list[tuple[Decision, list[str]]], int]:
    query = (query or "").strip()
    if not query:
        raise AppError("query_required", "Search query is required", status_code=400)
    if len(query) > 200:
        raise AppError("query_too_long", "Search query too long", status_code=400)
    if status_filter and status_filter not in VALID_STATUSES:
        raise AppError("invalid_filter", "Invalid status filter", status_code=400)
    if impact_filter and impact_filter not in VALID_IMPACTS:
        raise AppError("invalid_filter", "Invalid impact filter", status_code=400)
    if sort not in VALID_SORTS:
        raise AppError("invalid_sort", f"Unsupported sort: {sort}", status_code=400)

    conditions = [
        "organization_id = :org_id",
        "deleted_at IS NULL",
        "search_vector @@ websearch_to_tsquery('english', :q)",
    ]
    params: dict = {
        "org_id": ctx.organization.id,
        "q": query,
        "limit": limit,
        "offset": offset,
    }
    if status_filter:
        conditions.append("status = :status")
        params["status"] = status_filter
    if impact_filter:
        conditions.append("impact = :impact")
        params["impact"] = impact_filter
    if author_filter:
        conditions.append("author_id = :author_id")
        params["author_id"] = author_filter
    if tag_filter:
        conditions.append(
            "id IN (SELECT decision_id FROM decision_tags WHERE tag = :tag)"
        )
        params["tag"] = tag_filter.strip().lower()

    where_sql = " AND ".join(conditions)

    total = (
        await session.execute(
            text(f"SELECT COUNT(*) FROM decisions WHERE {where_sql}"), params
        )
    ).scalar_one()

    order_sql_map = {
        "relevance": "ts_rank(search_vector, websearch_to_tsquery('english', :q)) DESC, created_at DESC",
        "created_at_desc": "created_at DESC",
        "created_at_asc": "created_at ASC",
        "updated_at_desc": "updated_at DESC",
        "updated_at_asc": "updated_at ASC",
        "sequence_num_asc": "sequence_num ASC",
        "sequence_num_desc": "sequence_num DESC",
        "title_asc": "title ASC",
        "title_desc": "title DESC",
    }
    order_sql = order_sql_map[sort]

    rows = (
        await session.execute(
            text(
                f"SELECT id FROM decisions WHERE {where_sql} "
                f"ORDER BY {order_sql} LIMIT :limit OFFSET :offset"
            ),
            params,
        )
    ).all()
    ids = [r[0] for r in rows]

    if not ids:
        return [], int(total)

    decision_rows = (
        await session.execute(select(Decision).where(Decision.id.in_(ids)))
    ).scalars().all()
    by_id = {d.id: d for d in decision_rows}
    ordered = [by_id[i] for i in ids if i in by_id]

    tag_rows = (
        await session.execute(
            select(DecisionTag.decision_id, DecisionTag.tag).where(
                DecisionTag.decision_id.in_(ids)
            )
        )
    ).all()
    tags_by_decision: dict[uuid.UUID, list[str]] = {}
    for did, tag in tag_rows:
        tags_by_decision.setdefault(did, []).append(tag)
    for v in tags_by_decision.values():
        v.sort()

    return [(d, tags_by_decision.get(d.id, [])) for d in ordered], int(total)