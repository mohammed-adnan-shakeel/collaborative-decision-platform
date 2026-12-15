from uuid import UUID

from fastapi import APIRouter, Depends
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.permissions import Permission
from app.db.session import get_session
from app.dependencies.organization import OrgContext, get_org_context, require_permission
from app.models import OrganizationMember, User
from app.schemas.membership import MemberInfo, MemberListResponse, RoleChangeRequest
from app.schemas.organization import MessageResponse
from app.services import memberships as mem_svc

router = APIRouter(prefix="/organizations/{organization_id}/members", tags=["members"])


@router.get("", response_model=MemberListResponse)
async def list_members(
    ctx: OrgContext = Depends(require_permission(Permission.VIEW_DECISIONS)),
    session: AsyncSession = Depends(get_session),
):
    rows = (
        await session.execute(
            select(OrganizationMember, User)
            .join(User, User.id == OrganizationMember.user_id)
            .where(
                OrganizationMember.organization_id == ctx.organization.id,
                OrganizationMember.status == "active",
            )
            .order_by(OrganizationMember.joined_at)
        )
    ).all()
    return MemberListResponse(members=[MemberInfo.from_row(m, u) for m, u in rows])


@router.patch("/{user_id}", response_model=MessageResponse)
async def change_role(
    user_id: UUID,
    payload: RoleChangeRequest,
    ctx: OrgContext = Depends(require_permission(Permission.CHANGE_ROLES)),
    session: AsyncSession = Depends(get_session),
):
    await mem_svc.change_member_role(
        session, ctx.organization.id, user_id, payload.role, ctx.user.id
    )
    return MessageResponse(message="Role updated")


@router.delete("/{user_id}", response_model=MessageResponse)
async def remove_member(
    user_id: UUID,
    ctx: OrgContext = Depends(require_permission(Permission.REMOVE_MEMBER)),
    session: AsyncSession = Depends(get_session),
):
    await mem_svc.remove_member(session, ctx.organization.id, user_id, ctx.user.id)
    return MessageResponse(message="Member removed")