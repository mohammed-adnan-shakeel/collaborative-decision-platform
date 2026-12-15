from uuid import UUID

from fastapi import APIRouter, Depends, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.permissions import Permission
from app.db.session import get_session
from app.dependencies.organization import OrgContext, require_permission
from app.schemas.comment import (
    CommentCreateRequest,
    CommentInfo,
    CommentListResponse,
    CommentUpdateRequest,
)
from app.schemas.organization import MessageResponse
from app.services import comments as com_svc

router = APIRouter(prefix="/organizations/{organization_id}/decisions/{decision_id}/comments", tags=["comments"])


@router.get("", response_model=CommentListResponse)
async def list_comments(
    decision_id: UUID,
    ctx: OrgContext = Depends(require_permission(Permission.VIEW_DECISIONS)),
    session: AsyncSession = Depends(get_session),
):
    rows = await com_svc.list_comments(session, ctx, decision_id)
    return CommentListResponse(comments=[CommentInfo.from_model(c, u) for c, u in rows])


@router.post("", response_model=CommentInfo, status_code=status.HTTP_201_CREATED)
async def create_comment(
    decision_id: UUID,
    payload: CommentCreateRequest,
    ctx: OrgContext = Depends(require_permission(Permission.VIEW_DECISIONS)),
    session: AsyncSession = Depends(get_session),
):
    # Permission.COMMENT is checked inside the service
    comment = await com_svc.create_comment(
        session, ctx, decision_id, payload.body, payload.parent_comment_id,
    )
    # Re-fetch with author info for response
    rows = await com_svc.list_comments(session, ctx, decision_id)
    for c, u in rows:
        if c.id == comment.id:
            return CommentInfo.from_model(c, u)
    raise RuntimeError("Comment disappeared after creation")


@router.patch("/{comment_id}", response_model=CommentInfo)
async def update_comment(
    decision_id: UUID,
    comment_id: UUID,
    payload: CommentUpdateRequest,
    ctx: OrgContext = Depends(require_permission(Permission.VIEW_DECISIONS)),
    session: AsyncSession = Depends(get_session),
):
    comment = await com_svc.update_comment(session, ctx, decision_id, comment_id, payload.body)
    from app.models import User
    author = await session.get(User, comment.author_id)
    return CommentInfo.from_model(comment, author)


@router.delete("/{comment_id}", response_model=MessageResponse)
async def delete_comment(
    decision_id: UUID,
    comment_id: UUID,
    ctx: OrgContext = Depends(require_permission(Permission.VIEW_DECISIONS)),
    session: AsyncSession = Depends(get_session),
):
    await com_svc.delete_comment(session, ctx, decision_id, comment_id)
    return MessageResponse(message="Comment deleted")