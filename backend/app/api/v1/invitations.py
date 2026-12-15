from uuid import UUID

from fastapi import APIRouter, Depends, status
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.permissions import Permission
from app.db.session import get_session
from app.dependencies.auth import get_current_user
from app.dependencies.organization import OrgContext, get_org_context, require_permission
from app.models import OrganizationInvite, User
from app.schemas.invitation import (
    InvitationAcceptedResponse,
    InvitationAcceptRequest,
    InvitationCreateRequest,
    InvitationInfo,
    InvitationListResponse,
    InvitationPreviewResponse,
)
from app.schemas.organization import MessageResponse
from app.services import invitations as inv_svc

router = APIRouter(tags=["invitations"])


@router.post(
    "/organizations/{organization_id}/invitations",
    response_model=InvitationInfo, status_code=status.HTTP_201_CREATED,
)
async def create_invitation(
    payload: InvitationCreateRequest,
    ctx: OrgContext = Depends(require_permission(Permission.INVITE_MEMBER)),
    session: AsyncSession = Depends(get_session),
):
    invite, _ = await inv_svc.create_invitation(
        session, ctx.organization, ctx.settings, ctx.user, ctx.role,
        payload.email, payload.role, payload.max_uses, payload.expires_in_hours,
    )
    return InvitationInfo.from_model(invite)


@router.get("/organizations/{organization_id}/invitations", response_model=InvitationListResponse)
async def list_invitations(
    ctx: OrgContext = Depends(require_permission(Permission.INVITE_MEMBER)),
    session: AsyncSession = Depends(get_session),
):
    rows = (
        await session.execute(
            select(OrganizationInvite)
            .where(OrganizationInvite.organization_id == ctx.organization.id)
            .order_by(OrganizationInvite.created_at.desc())
        )
    ).scalars().all()
    return InvitationListResponse(invitations=[InvitationInfo.from_model(i) for i in rows])


@router.delete(
    "/organizations/{organization_id}/invitations/{invite_id}", response_model=MessageResponse
)
async def revoke_invitation(
    invite_id: UUID,
    ctx: OrgContext = Depends(require_permission(Permission.INVITE_MEMBER)),
    session: AsyncSession = Depends(get_session),
):
    await inv_svc.revoke_invitation(session, ctx.organization.id, invite_id, ctx.user.id)
    return MessageResponse(message="Invitation revoked")


@router.get("/invitations/{token}/preview", response_model=InvitationPreviewResponse)
async def preview(
    token: str,
    user: User = Depends(get_current_user),
    session: AsyncSession = Depends(get_session),
):
    invite, org = await inv_svc.preview_invitation(session, token)
    return InvitationPreviewResponse(
        organization_name=org.name, organization_slug=org.slug,
        role=invite.role, expires_at=invite.expires_at,
    )


@router.post("/invitations/accept", response_model=InvitationAcceptedResponse)
async def accept(
    payload: InvitationAcceptRequest,
    user: User = Depends(get_current_user),
    session: AsyncSession = Depends(get_session),
):
    member = await inv_svc.accept_invitation(session, payload.token, user)
    return InvitationAcceptedResponse(organization_id=member.organization_id, role=member.role)