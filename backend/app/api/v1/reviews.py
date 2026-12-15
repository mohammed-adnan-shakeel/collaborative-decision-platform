from uuid import UUID

from fastapi import APIRouter, Depends
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.permissions import Permission
from app.db.session import get_session
from app.dependencies.organization import OrgContext, get_org_context, require_permission
from app.schemas.decision import DecisionInfo
from app.schemas.review import (
    ReviewCreateRequest,
    ReviewInfo,
    ReviewListResponse,
    ReviewQueueItem,
    ReviewQueueResponse,
    ReviewSubmitResponse,
)
from app.services import reviews as rev_svc

router = APIRouter(prefix="/organizations/{organization_id}", tags=["reviews"])


@router.post("/decisions/{decision_id}/reviews", response_model=ReviewSubmitResponse)
async def submit_review(
    decision_id: UUID,
    payload: ReviewCreateRequest,
    ctx: OrgContext = Depends(require_permission(Permission.VIEW_DECISIONS)),
    session: AsyncSession = Depends(get_session),
):
    # Exact reviewer permission is validated inside the service.
    review, decision, tags = await rev_svc.submit_review(session, ctx, decision_id, payload)
    return ReviewSubmitResponse(
        review=ReviewInfo.from_model(review),
        decision=DecisionInfo.from_decision(decision, tags),
    )


@router.get("/decisions/{decision_id}/reviews", response_model=ReviewListResponse)
async def list_reviews_for_decision(
    decision_id: UUID,
    ctx: OrgContext = Depends(require_permission(Permission.VIEW_DECISIONS)),
    session: AsyncSession = Depends(get_session),
):
    rows = await rev_svc.list_reviews_for_decision(session, ctx, decision_id)
    return ReviewListResponse(reviews=[ReviewInfo.from_model(r) for r in rows])


@router.get("/reviews/mine", response_model=ReviewListResponse)
async def list_my_reviews(
    ctx: OrgContext = Depends(require_permission(Permission.VIEW_DECISIONS)),
    session: AsyncSession = Depends(get_session),
):
    rows = await rev_svc.list_my_reviews(session, ctx)
    return ReviewListResponse(reviews=[ReviewInfo.from_model(r) for r in rows])


@router.get("/reviews/queue", response_model=ReviewQueueResponse)
async def list_queue(
    ctx: OrgContext = Depends(require_permission(Permission.VIEW_DECISIONS)),
    session: AsyncSession = Depends(get_session),
):
    items = await rev_svc.list_queue(session, ctx)
    return ReviewQueueResponse(
        decisions=[
            ReviewQueueItem(
                decision=DecisionInfo.from_decision(d, tags),
                my_verdict_on_current_version=(r.verdict if r else None),
            )
            for d, tags, r in items
        ],
        total=len(items),
    )