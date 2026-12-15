import logging
import uuid
from datetime import datetime, timedelta, timezone

from sqlalchemy import func, select, text
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import get_settings
from app.core.domains import is_valid_slug
from app.core.errors import AppError
from app.core.permissions import Role
from app.models import Organization, OrganizationMember, OrganizationSettings, User
from app.services.audit import record_audit

logger = logging.getLogger(__name__)
OWNER_QUOTA = 3


async def create_organization(session: AsyncSession, user: User, name: str, slug: str) -> Organization:
    if not user.is_email_verified:
        raise AppError("email_not_verified", "Email verification required", status_code=403)
    slug = slug.strip().lower()
    if not is_valid_slug(slug):
        raise AppError("invalid_slug", "Slug must be 3-100 lowercase alphanumeric with dashes", status_code=400)

    # Serialize per-user to protect quota
    await session.execute(text("SELECT id FROM users WHERE id=:uid FOR UPDATE"), {"uid": user.id})

    owner_count = (
        await session.execute(
            select(func.count(OrganizationMember.id)).where(
                OrganizationMember.user_id == user.id,
                OrganizationMember.role == "owner",
                OrganizationMember.status == "active",
            )
        )
    ).scalar_one()
    if owner_count >= OWNER_QUOTA:
        raise AppError("quota_exceeded", "Organization ownership quota reached", status_code=409)

    existing = (
        await session.execute(select(Organization).where(Organization.slug == slug))
    ).scalar_one_or_none()
    if existing:
        raise AppError("slug_taken", "Organization slug already in use", status_code=409)

    org = Organization(name=name.strip(), slug=slug, created_by=user.id)
    session.add(org)
    try:
        await session.flush()
    except IntegrityError:
        await session.rollback()
        raise AppError("slug_taken", "Organization slug already in use", status_code=409)

    session.add(OrganizationMember(organization_id=org.id, user_id=user.id, role="owner", status="active"))
    session.add(OrganizationSettings(organization_id=org.id))
    await record_audit(
        session, entity_type="organization", entity_id=org.id, actor_id=user.id,
        action="org.created", organization_id=org.id, after={"name": org.name, "slug": org.slug},
    )
    await session.commit()
    return org


async def update_organization(session: AsyncSession, org: Organization, actor_id, name: str | None) -> Organization:
    before = {"name": org.name}
    if name is not None:
        org.name = name.strip()
    await record_audit(
        session, entity_type="organization", entity_id=org.id, actor_id=actor_id,
        action="org.updated", organization_id=org.id, before=before, after={"name": org.name},
    )
    await session.commit()
    return org


async def suspend_organization(session: AsyncSession, org: Organization, actor_id) -> None:
    if org.status == "suspended":
        return
    org.status = "suspended"
    org.suspended_at = datetime.now(timezone.utc)
    await record_audit(
        session, entity_type="organization", entity_id=org.id, actor_id=actor_id,
        action="org.suspended", organization_id=org.id,
    )
    await session.commit()


async def restore_organization(session: AsyncSession, org: Organization, actor_id) -> None:
    if org.status != "suspended":
        raise AppError("invalid_state", "Organization is not suspended", status_code=400)
    org.status = "active"
    org.suspended_at = None
    await record_audit(
        session, entity_type="organization", entity_id=org.id, actor_id=actor_id,
        action="org.restored", organization_id=org.id,
    )
    await session.commit()


async def request_organization_deletion(session: AsyncSession, org: Organization, actor_id) -> None:
    if org.status == "pending_deletion":
        raise AppError("invalid_state", "Already pending deletion", status_code=400)
    if org.pending_transfer_to is not None:
        raise AppError("transfer_pending", "Resolve pending ownership transfer first", status_code=400)
    now = datetime.now(timezone.utc)
    org.status = "pending_deletion"
    org.deletion_scheduled_at = now + timedelta(days=30)
    await record_audit(
        session, entity_type="organization", entity_id=org.id, actor_id=actor_id,
        action="org.deletion_requested", organization_id=org.id,
        after={"scheduled_at": org.deletion_scheduled_at.isoformat()},
    )
    await session.commit()


async def cancel_organization_deletion(session: AsyncSession, org: Organization, actor_id) -> None:
    if org.status != "pending_deletion":
        raise AppError("invalid_state", "Organization is not pending deletion", status_code=400)
    org.status = "active"
    org.deletion_scheduled_at = None
    await record_audit(
        session, entity_type="organization", entity_id=org.id, actor_id=actor_id,
        action="org.deletion_cancelled", organization_id=org.id,
    )
    await session.commit()


# ---------- Ownership transfer ----------
TRANSFER_TTL = timedelta(days=7)


async def initiate_ownership_transfer(
    session: AsyncSession, ctx_org: Organization, ctx_member: OrganizationMember,
    ctx_actor: User, to_user_id: uuid.UUID, new_role_for_me: str,
) -> None:
    if str(to_user_id) == str(ctx_actor.id):
        raise AppError("self_transfer", "Cannot transfer ownership to yourself", status_code=400)
    if Role(new_role_for_me) not in {Role.REVIEWER, Role.MEMBER, Role.VIEWER}:
        raise AppError("invalid_role", "new_role_for_me must be reviewer, member, or viewer", status_code=400)

    target_member = (
        await session.execute(
            select(OrganizationMember).where(
                OrganizationMember.organization_id == ctx_org.id,
                OrganizationMember.user_id == to_user_id,
                OrganizationMember.status == "active",
            )
        )
    ).scalar_one_or_none()
    if not target_member:
        raise AppError("not_found", "Recipient is not an active member", status_code=404)

    # Recipient's ownership quota check
    rcpt_owners = (
        await session.execute(
            select(func.count(OrganizationMember.id)).where(
                OrganizationMember.user_id == to_user_id,
                OrganizationMember.role == "owner",
                OrganizationMember.status == "active",
            )
        )
    ).scalar_one()
    if rcpt_owners >= OWNER_QUOTA:
        raise AppError("quota_exceeded", "Recipient has reached ownership quota", status_code=409)

    ctx_org.pending_transfer_to = to_user_id
    ctx_org.pending_transfer_new_role = new_role_for_me
    ctx_org.pending_transfer_expires_at = datetime.now(timezone.utc) + TRANSFER_TTL
    await record_audit(
        session, entity_type="organization", entity_id=ctx_org.id, actor_id=ctx_actor.id,
        action="org.transfer_initiated", organization_id=ctx_org.id,
        after={"to_user_id": str(to_user_id), "new_role_for_me": new_role_for_me},
    )
    await session.commit()


async def accept_ownership_transfer(session: AsyncSession, org: Organization, user: User) -> None:
    if org.pending_transfer_to != user.id:
        raise AppError("not_found", "No pending transfer", status_code=404)
    now = datetime.now(timezone.utc)
    if org.pending_transfer_expires_at and org.pending_transfer_expires_at < now:
        org.pending_transfer_to = None
        await session.commit()
        raise AppError("transfer_expired", "Ownership transfer expired", status_code=400)

    # Lock and re-verify current owners
    owners = (
        await session.execute(
            select(OrganizationMember).where(
                OrganizationMember.organization_id == org.id,
                OrganizationMember.role == "owner",
                OrganizationMember.status == "active",
            )
        )
    ).scalars().all()
    if not owners:
        raise AppError("no_owner", "Organization has no active owner", status_code=409)

    # Recipient must be an active member
    rcpt = (
        await session.execute(
            select(OrganizationMember).where(
                OrganizationMember.organization_id == org.id,
                OrganizationMember.user_id == user.id,
                OrganizationMember.status == "active",
            )
        )
    ).scalar_one_or_none()
    if not rcpt:
        raise AppError("not_member", "Recipient is no longer a member", status_code=409)

    new_role_old_owner = Role(org.pending_transfer_new_role or "reviewer")
    rcpt.role = "owner"
    for owner in owners:
        if owner.user_id != user.id:
            owner.role = new_role_old_owner.value
    org.pending_transfer_to = None
    org.pending_transfer_new_role = None
    org.pending_transfer_expires_at = None

    await record_audit(
        session, entity_type="organization", entity_id=org.id, actor_id=user.id,
        action="org.transfer_accepted", organization_id=org.id,
        after={"old_owner_new_role": new_role_old_owner.value},
    )
    await session.commit()


async def decline_ownership_transfer(session: AsyncSession, org: Organization, user: User) -> None:
    if org.pending_transfer_to != user.id:
        raise AppError("not_found", "No pending transfer", status_code=404)
    org.pending_transfer_to = None
    org.pending_transfer_new_role = None
    org.pending_transfer_expires_at = None
    await record_audit(
        session, entity_type="organization", entity_id=org.id, actor_id=user.id,
        action="org.transfer_declined", organization_id=org.id,
    )
    await session.commit()


async def cancel_ownership_transfer(session: AsyncSession, org: Organization, actor_id) -> None:
    if org.pending_transfer_to is None:
        raise AppError("not_found", "No pending transfer", status_code=404)
    org.pending_transfer_to = None
    org.pending_transfer_new_role = None
    org.pending_transfer_expires_at = None
    await record_audit(
        session, entity_type="organization", entity_id=org.id, actor_id=actor_id,
        action="org.transfer_cancelled", organization_id=org.id,
    )
    await session.commit()