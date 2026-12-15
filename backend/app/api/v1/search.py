from uuid import UUID

from fastapi import APIRouter, Depends, Query
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.permissions import Permission
from app.db.session import get_session
from app.dependencies.organization import OrgContext, require_permission
from app.schemas.decision import DecisionInfo
from app.schemas.search import SearchResponse
from app.services import search as search_svc

router = APIRouter(prefix="/organizations/{organization_id}/search", tags=["search"])


@router.get("", response_model=SearchResponse)
async def search(
    ctx: OrgContext = Depends(require_permission(Permission.VIEW_DECISIONS)),
    session: AsyncSession = Depends(get_session),
    q: str = Query(..., min_length=1, max_length=200),
    status_filter: str | None = Query(default=None, alias="status"),
    impact_filter: str | None = Query(default=None, alias="impact"),
    tag: str | None = Query(default=None),
    author_id: UUID | None = Query(default=None),
    sort: str = Query(default="relevance"),
    limit: int = Query(default=20, ge=1, le=100),
    offset: int = Query(default=0, ge=0),
):
    rows, total = await search_svc.search_decisions(
        session, ctx, q,
        status_filter=status_filter, impact_filter=impact_filter,
        tag_filter=tag, author_filter=author_id,
        sort=sort, limit=limit, offset=offset,
    )
    return SearchResponse(
        query=q,
        decisions=[DecisionInfo.from_decision(d, tags) for d, tags in rows],
        total=total, limit=limit, offset=offset,
    )