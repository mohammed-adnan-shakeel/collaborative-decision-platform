from uuid import UUID

from fastapi import APIRouter, Depends, status
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.permissions import Permission
from app.db.session import get_session
from app.dependencies.auth import get_current_user
from app.dependencies.organization import OrgContext, require_permission
from app.models import OrganizationDomainVerification, User
from app.schemas.domain import (
    AutoJoinScanResponse,
    DomainChallengeRequest,
    DomainChallengeResponse,
    DomainListResponse,
    DomainVerificationInfo,
)
from app.schemas.organization import MessageResponse
from app.services import domains as dom_svc

router = APIRouter(tags=["domains"])


@router.post(
    "/organizations/{organization_id}/domains",
    response_model=DomainChallengeResponse, status_code=status.HTTP_201_CREATED,
)
async def create_challenge(
    payload: DomainChallengeRequest,
    ctx: OrgContext = Depends(require_permission(Permission.VERIFY_DOMAIN)),
    session: AsyncSession = Depends(get_session),
):
    challenge, token = await dom_svc.create_challenge(
        session, ctx.organization, ctx.user, payload.domain
    )
    return DomainChallengeResponse(
        id=challenge.id, domain=challenge.domain,
        record_name=dom_svc._txt_name(challenge.domain),
        record_value=token, expires_at=challenge.expires_at,
    )


@router.get("/organizations/{organization_id}/domains", response_model=DomainListResponse)
async def list_domains(
    ctx: OrgContext = Depends(require_permission(Permission.VERIFY_DOMAIN)),
    session: AsyncSession = Depends(get_session),
):
    rows = (
        await session.execute(
            select(OrganizationDomainVerification)
            .where(OrganizationDomainVerification.organization_id == ctx.organization.id)
            .order_by(OrganizationDomainVerification.created_at.desc())
        )
    ).scalars().all()
    return DomainListResponse(domains=[
        DomainVerificationInfo(
            id=r.id, domain=r.domain, status=r.status,
            expires_at=r.expires_at, verified_at=r.verified_at,
        )
        for r in rows
    ])


@router.post(
    "/organizations/{organization_id}/domains/{challenge_id}/verify",
    response_model=DomainVerificationInfo,
)
async def verify_domain(
    challenge_id: UUID,
    ctx: OrgContext = Depends(require_permission(Permission.VERIFY_DOMAIN)),
    session: AsyncSession = Depends(get_session),
):
    challenge = await dom_svc.verify_challenge(session, ctx.organization, ctx.user, challenge_id)
    return DomainVerificationInfo(
        id=challenge.id, domain=challenge.domain, status=challenge.status,
        expires_at=challenge.expires_at, verified_at=challenge.verified_at,
    )


@router.delete(
    "/organizations/{organization_id}/domains/{challenge_id}", response_model=MessageResponse
)
async def remove_domain(
    challenge_id: UUID,
    ctx: OrgContext = Depends(require_permission(Permission.VERIFY_DOMAIN)),
    session: AsyncSession = Depends(get_session),
):
    await dom_svc.remove_domain(session, ctx.organization, ctx.user, challenge_id)
    return MessageResponse(message="Domain removed")


@router.post("/me/autojoin/scan", response_model=AutoJoinScanResponse)
async def scan_autojoin(
    user: User = Depends(get_current_user),
    session: AsyncSession = Depends(get_session),
):
    joined = await dom_svc.scan_autojoin_for_user(session, user)
    return AutoJoinScanResponse(joined_organization_ids=joined)