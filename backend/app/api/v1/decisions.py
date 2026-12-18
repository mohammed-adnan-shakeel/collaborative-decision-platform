from uuid import UUID

from fastapi import APIRouter, Depends, Query, status
from fastapi.responses import Response
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.errors import AppError
from app.core.permissions import Permission
from app.db.session import get_session
from app.dependencies.organization import OrgContext, require_permission
from app.schemas.decision import (
    DecisionCreateRequest,
    DecisionInfo,
    DecisionListResponse,
    DecisionUpdateRequest,
    DecisionVersionInfo,
    DecisionVersionListResponse,
)
from app.schemas.organization import MessageResponse
from app.schemas.public import PublishResponse
from app.services import decisions as dec_svc
from app.services import export as export_svc
from app.services import public_share as pub_svc

router = APIRouter(prefix="/organizations/{organization_id}/decisions", tags=["decisions"])


@router.post("", response_model=DecisionInfo, status_code=status.HTTP_201_CREATED)
async def create_decision(
    payload: DecisionCreateRequest,
    ctx: OrgContext = Depends(require_permission(Permission.CREATE_DECISION)),
    session: AsyncSession = Depends(get_session),
):
    decision, tags = await dec_svc.create_decision(session, ctx, payload)
    return DecisionInfo.from_decision(decision, tags)


@router.get("", response_model=DecisionListResponse)
async def list_decisions(
    ctx: OrgContext = Depends(require_permission(Permission.VIEW_DECISIONS)),
    session: AsyncSession = Depends(get_session),
    status_filter: str | None = Query(default=None, alias="status"),
    impact_filter: str | None = Query(default=None, alias="impact"),
    tag: str | None = Query(default=None),
    author_id: UUID | None = Query(default=None),
    sort: str = Query(default="created_at_desc"),
    limit: int = Query(default=20, ge=1, le=100),
    offset: int = Query(default=0, ge=0),
):
    rows, total = await dec_svc.list_decisions(
        session, ctx,
        status_filter=status_filter, impact_filter=impact_filter,
        tag_filter=tag, author_filter=author_id,
        sort=sort, limit=limit, offset=offset,
    )
    return DecisionListResponse(
        decisions=[DecisionInfo.from_decision(d, t) for d, t in rows],
        total=total, limit=limit, offset=offset,
    )


@router.get("/{decision_id}", response_model=DecisionInfo)
async def get_decision(
    decision_id: UUID,
    ctx: OrgContext = Depends(require_permission(Permission.VIEW_DECISIONS)),
    session: AsyncSession = Depends(get_session),
):
    decision, tags = await dec_svc.get_decision(session, ctx, decision_id)
    return DecisionInfo.from_decision(decision, tags)


@router.patch("/{decision_id}", response_model=DecisionInfo)
async def update_decision(
    decision_id: UUID,
    payload: DecisionUpdateRequest,
    ctx: OrgContext = Depends(require_permission(Permission.VIEW_DECISIONS)),
    session: AsyncSession = Depends(get_session),
):
    # Exact permission (EDIT_OWN_DRAFT vs EDIT_OTHERS_DRAFT) is checked inside the service.
    decision, tags = await dec_svc.update_draft(session, ctx, decision_id, payload)
    return DecisionInfo.from_decision(decision, tags)


@router.delete("/{decision_id}", response_model=MessageResponse)
async def delete_draft(
    decision_id: UUID,
    ctx: OrgContext = Depends(require_permission(Permission.VIEW_DECISIONS)),
    session: AsyncSession = Depends(get_session),
):
    await dec_svc.soft_delete_draft(session, ctx, decision_id)
    return MessageResponse(message="Draft deleted")


@router.post("/{decision_id}/submit", response_model=DecisionInfo)
async def submit_decision(
    decision_id: UUID,
    ctx: OrgContext = Depends(require_permission(Permission.SUBMIT_DECISION)),
    session: AsyncSession = Depends(get_session),
):
    decision, tags = await dec_svc.submit_decision(session, ctx, decision_id)
    return DecisionInfo.from_decision(decision, tags)


@router.get("/{decision_id}/versions", response_model=DecisionVersionListResponse)
async def list_versions(
    decision_id: UUID,
    ctx: OrgContext = Depends(require_permission(Permission.VIEW_DECISIONS)),
    session: AsyncSession = Depends(get_session),
):
    versions = await dec_svc.list_versions(session, ctx, decision_id)
    return DecisionVersionListResponse(
        versions=[DecisionVersionInfo.from_version(v) for v in versions]
    )


@router.get("/{decision_id}/versions/{version_number}", response_model=DecisionVersionInfo)
async def get_version(
    decision_id: UUID,
    version_number: int,
    ctx: OrgContext = Depends(require_permission(Permission.VIEW_DECISIONS)),
    session: AsyncSession = Depends(get_session),
):
    v = await dec_svc.get_version(session, ctx, decision_id, version_number)
    return DecisionVersionInfo.from_version(v)


# ---------- Public visibility ----------
@router.post("/{decision_id}/publish", response_model=PublishResponse)
async def publish_decision(
    decision_id: UUID,
    ctx: OrgContext = Depends(require_permission(Permission.VIEW_DECISIONS)),
    session: AsyncSession = Depends(get_session),
):
    decision = await pub_svc.publish_decision(session, ctx, decision_id)
    return PublishResponse(public_slug=decision.public_slug, is_public=decision.is_public)


@router.delete("/{decision_id}/publish", response_model=PublishResponse)
async def revoke_public(
    decision_id: UUID,
    ctx: OrgContext = Depends(require_permission(Permission.VIEW_DECISIONS)),
    session: AsyncSession = Depends(get_session),
):
    decision = await pub_svc.revoke_public(session, ctx, decision_id)
    return PublishResponse(public_slug=decision.public_slug, is_public=decision.is_public)


# ---------- Export ----------
@router.get("/{decision_id}/export")
async def export_decision(
    decision_id: UUID,
    ctx: OrgContext = Depends(require_permission(Permission.VIEW_DECISIONS)),
    session: AsyncSession = Depends(get_session),
    format: str = "markdown",
):
    if format == "markdown":
        content, filename = await export_svc.export_markdown(session, ctx, decision_id)
        media_type = "text/markdown; charset=utf-8"
    elif format == "json":
        content, filename = await export_svc.export_json(session, ctx, decision_id)
        media_type = "application/json; charset=utf-8"
    else:
        raise AppError("invalid_format", "Format must be 'markdown' or 'json'", status_code=400)

    headers = {
        "Content-Disposition": f'attachment; filename="{filename}"',
        "Cache-Control": "no-store",
    }
    return Response(content=content, media_type=media_type, headers=headers)