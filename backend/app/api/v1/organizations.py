from uuid import UUID

from fastapi import APIRouter, Depends, status
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.errors import AppError
from app.core.permissions import Permission
from app.db.session import get_session
from app.dependencies.auth import get_current_user
from app.dependencies.organization import OrgContext, get_org_context, require_permission
from app.models import Organization, OrganizationMember, OrganizationSettings, User
from app.schemas.organization import (
    MessageResponse,
    OrganizationCreateRequest,
    OrganizationListResponse,
    OrganizationResponse,
    OrganizationUpdateRequest,
    OwnershipTransferInitiateRequest,
    PendingTransferInfo,
    PendingTransferListResponse,
    SettingsResponse,
    SettingsUpdateRequest,
)
from app.services import organizations as org_svc

router = APIRouter(prefix="/organizations", tags=["organizations"])


@router.post("", response_model=OrganizationResponse, status_code=status.HTTP_201_CREATED)
async def create_org(
    payload: OrganizationCreateRequest,
    user: User = Depends(get_current_user),
    session: AsyncSession = Depends(get_session),
):
    org = await org_svc.create_organization(session, user, payload.name, payload.slug)
    return OrganizationResponse.from_org(org, my_role="owner")


@router.get("", response_model=OrganizationListResponse)
async def list_my_orgs(
    user: User = Depends(get_current_user),
    session: AsyncSession = Depends(get_session),
):
    rows = (
        await session.execute(
            select(Organization, OrganizationMember.role)
            .join(OrganizationMember, OrganizationMember.organization_id == Organization.id)
            .where(
                OrganizationMember.user_id == user.id,
                OrganizationMember.status == "active",
                Organization.deleted_at.is_(None),
            )
        )
    ).all()
    return OrganizationListResponse(
        organizations=[OrganizationResponse.from_org(o, role) for o, role in rows]
    )


@router.get("/{organization_id}", response_model=OrganizationResponse)
async def get_org(ctx: OrgContext = Depends(get_org_context)):
    return OrganizationResponse.from_org(ctx.organization, ctx.role.value)


@router.patch("/{organization_id}", response_model=OrganizationResponse)
async def update_org(
    payload: OrganizationUpdateRequest,
    ctx: OrgContext = Depends(require_permission(Permission.MANAGE_SETTINGS)),
    session: AsyncSession = Depends(get_session),
):
    org = await org_svc.update_organization(session, ctx.organization, ctx.user.id, payload.name)
    return OrganizationResponse.from_org(org, ctx.role.value)


@router.post("/{organization_id}/suspend", response_model=MessageResponse)
async def suspend(
    ctx: OrgContext = Depends(require_permission(Permission.SUSPEND_ORG)),
    session: AsyncSession = Depends(get_session),
):
    await org_svc.suspend_organization(session, ctx.organization, ctx.user.id)
    return MessageResponse(message="Organization suspended")


@router.post("/{organization_id}/restore", response_model=MessageResponse)
async def restore(
    ctx: OrgContext = Depends(require_permission(Permission.SUSPEND_ORG)),
    session: AsyncSession = Depends(get_session),
):
    await org_svc.restore_organization(session, ctx.organization, ctx.user.id)
    return MessageResponse(message="Organization restored")


@router.delete("/{organization_id}", response_model=MessageResponse)
async def request_delete(
    ctx: OrgContext = Depends(require_permission(Permission.DELETE_ORG)),
    session: AsyncSession = Depends(get_session),
):
    await org_svc.request_organization_deletion(session, ctx.organization, ctx.user.id)
    return MessageResponse(message="Organization scheduled for deletion in 30 days")


@router.post("/{organization_id}/deletion/cancel", response_model=MessageResponse)
async def cancel_delete(
    ctx: OrgContext = Depends(require_permission(Permission.DELETE_ORG)),
    session: AsyncSession = Depends(get_session),
):
    await org_svc.cancel_organization_deletion(session, ctx.organization, ctx.user.id)
    return MessageResponse(message="Deletion cancelled")


# ---------- Settings ----------
@router.get("/{organization_id}/settings", response_model=SettingsResponse)
async def get_settings(ctx: OrgContext = Depends(get_org_context)):
    return SettingsResponse.from_settings(ctx.settings)


@router.patch("/{organization_id}/settings", response_model=SettingsResponse)
async def update_settings(
    payload: SettingsUpdateRequest,
    ctx: OrgContext = Depends(require_permission(Permission.MANAGE_SETTINGS)),
    session: AsyncSession = Depends(get_session),
):
    s = ctx.settings
    for field in ("allow_reviewer_invites", "allow_owner_edit_others_draft",
                  "allow_reviewer_audit_view", "auto_join_enabled", "auto_join_role"):
        val = getattr(payload, field)
        if val is not None:
            setattr(s, field, val)
    await session.commit()
    return SettingsResponse.from_settings(s)


# ---------- Ownership transfer ----------
@router.post("/{organization_id}/ownership-transfer", response_model=MessageResponse)
async def initiate_transfer(
    payload: OwnershipTransferInitiateRequest,
    ctx: OrgContext = Depends(require_permission(Permission.TRANSFER_OWNERSHIP)),
    session: AsyncSession = Depends(get_session),
):
    await org_svc.initiate_ownership_transfer(
        session, ctx.organization, ctx.membership, ctx.user,
        payload.to_user_id, payload.new_role_for_me,
    )
    return MessageResponse(message="Ownership transfer initiated")


@router.post("/{organization_id}/ownership-transfer/accept", response_model=MessageResponse)
async def accept_transfer(
    organization_id: UUID,
    user: User = Depends(get_current_user),
    session: AsyncSession = Depends(get_session),
):
    org = await session.get(Organization, organization_id)
    if not org:
        raise AppError("not_found", "Not found", status_code=404)
    await org_svc.accept_ownership_transfer(session, org, user)
    return MessageResponse(message="Ownership transferred")


@router.post("/{organization_id}/ownership-transfer/decline", response_model=MessageResponse)
async def decline_transfer(
    organization_id: UUID,
    user: User = Depends(get_current_user),
    session: AsyncSession = Depends(get_session),
):
    org = await session.get(Organization, organization_id)
    if not org:
        raise AppError("not_found", "Not found", status_code=404)
    await org_svc.decline_ownership_transfer(session, org, user)
    return MessageResponse(message="Ownership transfer declined")


@router.delete("/{organization_id}/ownership-transfer", response_model=MessageResponse)
async def cancel_transfer(
    ctx: OrgContext = Depends(require_permission(Permission.TRANSFER_OWNERSHIP)),
    session: AsyncSession = Depends(get_session),
):
    await org_svc.cancel_ownership_transfer(session, ctx.organization, ctx.user.id)
    return MessageResponse(message="Ownership transfer cancelled")


@router.get("/me/pending-transfers", response_model=PendingTransferListResponse)
async def list_my_pending_transfers(
    user: User = Depends(get_current_user),
    session: AsyncSession = Depends(get_session),
):
    rows = (
        await session.execute(
            select(Organization).where(
                Organization.pending_transfer_to == user.id,
                Organization.pending_transfer_expires_at > __import__("datetime").datetime.now(
                    __import__("datetime").timezone.utc
                ),
            )
        )
    ).scalars().all()
    result: list[PendingTransferInfo] = []
    for org in rows:
        creator_id = org.created_by
        if creator_id is None:
            continue
        creator = await session.get(User, creator_id)
        if not creator:
            continue
        result.append(PendingTransferInfo(
            organization_id=org.id, organization_name=org.name, organization_slug=org.slug,
            from_user_id=creator.id, from_user_email=creator.email,
            from_user_full_name=creator.full_name,
            expires_at=org.pending_transfer_expires_at,
        ))
    return PendingTransferListResponse(transfers=result)