from dataclasses import dataclass
from uuid import UUID

from fastapi import Depends
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.errors import AppError
from app.core.permissions import Permission, Role, can
from app.db.session import get_session
from app.dependencies.auth import get_current_user
from app.models import Organization, OrganizationMember, OrganizationSettings, User


@dataclass
class OrgContext:
    user: User
    organization: Organization
    membership: OrganizationMember
    settings: OrganizationSettings
    role: Role


async def get_org_context(
    organization_id: UUID,
    user: User = Depends(get_current_user),
    session: AsyncSession = Depends(get_session),
) -> OrgContext:
    org = await session.get(Organization, organization_id)
    if not org or org.deleted_at:
        raise AppError("not_found", "Organization not found", status_code=404)
    membership = (
        await session.execute(
            select(OrganizationMember).where(
                OrganizationMember.organization_id == organization_id,
                OrganizationMember.user_id == user.id,
                OrganizationMember.status == "active",
            )
        )
    ).scalar_one_or_none()
    if not membership:
        # Do not leak existence to non-members
        raise AppError("not_found", "Organization not found", status_code=404)
    settings = await session.get(OrganizationSettings, organization_id)
    if settings is None:
        settings = OrganizationSettings(organization_id=organization_id)
        session.add(settings)
        await session.flush()
    return OrgContext(
        user=user, organization=org, membership=membership,
        settings=settings, role=Role(membership.role),
    )


def require_permission(permission: Permission):
    async def _check(ctx: OrgContext = Depends(get_org_context)) -> OrgContext:
        if ctx.organization.status == "suspended" and permission not in {
            Permission.SUSPEND_ORG, Permission.DELETE_ORG,
        }:
            raise AppError("org_suspended", "Organization is suspended", status_code=403)
        if ctx.organization.status == "pending_deletion" and permission != Permission.DELETE_ORG:
            raise AppError("org_pending_deletion", "Organization is pending deletion", status_code=403)
        if not can(ctx.role, permission, ctx.settings):
            raise AppError("forbidden", "Permission denied", status_code=403)
        return ctx
    return _check