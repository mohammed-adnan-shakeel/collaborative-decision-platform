import uuid
from datetime import datetime, timezone

from sqlalchemy import func, select, text
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.errors import AppError
from app.core.permissions import Role
from app.models import OrganizationMember, User
from app.services.audit import record_audit


async def change_member_role(
    session: AsyncSession, organization_id: uuid.UUID, target_user_id: uuid.UUID,
    new_role: str, actor_id: uuid.UUID,
) -> OrganizationMember:
    new_role_enum = Role(new_role)
    await session.execute(
        text("SELECT id FROM organizations WHERE id=:oid FOR UPDATE"), {"oid": organization_id}
    )
    target = (
        await session.execute(
            select(OrganizationMember).where(
                OrganizationMember.organization_id == organization_id,
                OrganizationMember.user_id == target_user_id,
                OrganizationMember.status == "active",
            )
        )
    ).scalar_one_or_none()
    if not target:
        raise AppError("not_found", "Member not found", status_code=404)

    # Last-owner invariant
    if target.role == "owner" and new_role_enum != Role.OWNER:
        owner_count = (
            await session.execute(
                select(func.count(OrganizationMember.id)).where(
                    OrganizationMember.organization_id == organization_id,
                    OrganizationMember.role == "owner",
                    OrganizationMember.status == "active",
                )
            )
        ).scalar_one()
        if owner_count <= 1:
            raise AppError("last_owner", "Organization must retain at least one owner", status_code=409)

    before = {"role": target.role}
    target.role = new_role_enum.value
    await record_audit(
        session, entity_type="organization_member", entity_id=target.id,
        actor_id=actor_id, action="member.role_changed", organization_id=organization_id,
        before=before, after={"role": target.role},
    )
    await session.commit()
    return target


async def remove_member(
    session: AsyncSession, organization_id: uuid.UUID, target_user_id: uuid.UUID, actor_id: uuid.UUID,
) -> None:
    await session.execute(
        text("SELECT id FROM organizations WHERE id=:oid FOR UPDATE"), {"oid": organization_id}
    )
    target = (
        await session.execute(
            select(OrganizationMember).where(
                OrganizationMember.organization_id == organization_id,
                OrganizationMember.user_id == target_user_id,
                OrganizationMember.status == "active",
            )
        )
    ).scalar_one_or_none()
    if not target:
        raise AppError("not_found", "Member not found", status_code=404)

    if target.role == "owner":
        owner_count = (
            await session.execute(
                select(func.count(OrganizationMember.id)).where(
                    OrganizationMember.organization_id == organization_id,
                    OrganizationMember.role == "owner",
                    OrganizationMember.status == "active",
                )
            )
        ).scalar_one()
        if owner_count <= 1:
            raise AppError("last_owner", "Organization must retain at least one owner", status_code=409)

    target.status = "removed"
    target.removed_at = datetime.now(timezone.utc)
    await record_audit(
        session, entity_type="organization_member", entity_id=target.id,
        actor_id=actor_id, action="member.removed", organization_id=organization_id,
    )
    await session.commit()