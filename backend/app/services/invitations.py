import uuid
from datetime import datetime, timedelta, timezone

from sqlalchemy import func, select, text
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import get_settings
from app.core.errors import AppError
from app.core.permissions import Role, can_invite_role
from app.core.security import generate_opaque_token, hash_opaque_token
from app.models import Organization, OrganizationInvite, OrganizationMember, User
from app.services.audit import record_audit
from app.services.email.service import send_email_with_retry

MEMBER_QUOTA = 15


def _invite_email_body(org_name: str, role: str, token: str, expires_at: datetime) -> tuple[str, str]:
    when = expires_at.strftime("%Y-%m-%d %H:%M UTC")
    text_body = (
        f"You have been invited to join {org_name} as a {role}.\n\n"
        f"Accept using this token: {token}\n\nExpires {when}."
    )
    html = (
        f"<p>You have been invited to join <b>{org_name}</b> as a <b>{role}</b>.</p>"
        f"<p>Accept using this token:</p><p><code>{token}</code></p><p>Expires {when}.</p>"
    )
    return text_body, html


async def create_invitation(
    session: AsyncSession,
    organization: Organization,
    settings,
    inviter: User,
    inviter_role: Role,
    email: str,
    role_str: str,
    max_uses: int,
    expires_in_hours: int,
) -> tuple[OrganizationInvite, str]:
    email = email.strip().lower()
    target_role = Role(role_str)
    if not can_invite_role(inviter_role, target_role):
        raise AppError("forbidden", "You cannot invite that role", status_code=403)

    # Already-member check (only if the email maps to an existing user)
    existing_user = (
        await session.execute(select(User).where(func.lower(User.email) == email))
    ).scalar_one_or_none()
    if existing_user:
        existing_member = (
            await session.execute(
                select(OrganizationMember).where(
                    OrganizationMember.organization_id == organization.id,
                    OrganizationMember.user_id == existing_user.id,
                    OrganizationMember.status == "active",
                )
            )
        ).scalar_one_or_none()
        if existing_member:
            raise AppError("already_member", "User is already a member", status_code=409)

    token = generate_opaque_token(32)
    expires_at = datetime.now(timezone.utc) + timedelta(hours=expires_in_hours)
    invite = OrganizationInvite(
        organization_id=organization.id,
        email=email,
        role=target_role.value,
        token_hash=hash_opaque_token(token),
        expires_at=expires_at,
        max_uses=max_uses,
        created_by=inviter.id,
    )
    session.add(invite)
    await session.flush()
    await record_audit(
        session, entity_type="organization_invite", entity_id=invite.id, actor_id=inviter.id,
        action="inv.created", organization_id=organization.id,
        after={"email": email, "role": target_role.value, "max_uses": max_uses},
    )
    await session.commit()

    body_text, html = _invite_email_body(organization.name, target_role.value, token, expires_at)
    await send_email_with_retry(email, f"Invitation to {organization.name} on CDAP", body_text, html)
    return invite, token


async def revoke_invitation(
    session: AsyncSession, organization_id: uuid.UUID, invite_id: uuid.UUID, actor_id: uuid.UUID,
) -> None:
    invite = (
        await session.execute(
            select(OrganizationInvite).where(
                OrganizationInvite.id == invite_id,
                OrganizationInvite.organization_id == organization_id,
            )
        )
    ).scalar_one_or_none()
    if not invite:
        raise AppError("not_found", "Invitation not found", status_code=404)
    if invite.revoked_at:
        return
    invite.revoked_at = datetime.now(timezone.utc)
    await record_audit(
        session, entity_type="organization_invite", entity_id=invite.id, actor_id=actor_id,
        action="inv.revoked", organization_id=organization_id,
    )
    await session.commit()


async def preview_invitation(session: AsyncSession, token: str) -> tuple[OrganizationInvite, Organization]:
    invite = (
        await session.execute(
            select(OrganizationInvite).where(
                OrganizationInvite.token_hash == hash_opaque_token(token)
            )
        )
    ).scalar_one_or_none()
    if not invite:
        raise AppError("invalid_token", "Invalid invitation", status_code=400)
    now = datetime.now(timezone.utc)
    if invite.revoked_at:
        raise AppError("invite_revoked", "Invitation has been revoked", status_code=400)
    if invite.expires_at < now:
        raise AppError("invite_expired", "Invitation has expired", status_code=400)
    if invite.used_count >= invite.max_uses:
        raise AppError("invite_exhausted", "Invitation has been fully used", status_code=400)
    org = await session.get(Organization, invite.organization_id)
    if not org or org.deleted_at or org.status != "active":
        raise AppError("org_unavailable", "Organization unavailable", status_code=400)
    return invite, org


async def accept_invitation(session: AsyncSession, token: str, user: User) -> OrganizationMember:
    if not user.is_email_verified:
        raise AppError("email_not_verified", "Verify your email first", status_code=403)

    invite = (
        await session.execute(
            select(OrganizationInvite)
            .where(OrganizationInvite.token_hash == hash_opaque_token(token))
            .with_for_update()
        )
    ).scalar_one_or_none()
    if not invite:
        raise AppError("invalid_token", "Invalid invitation", status_code=400)
    now = datetime.now(timezone.utc)
    if invite.revoked_at:
        raise AppError("invite_revoked", "Invitation has been revoked", status_code=400)
    if invite.expires_at < now:
        raise AppError("invite_expired", "Invitation has expired", status_code=400)
    if invite.used_count >= invite.max_uses:
        raise AppError("invite_exhausted", "Invitation has been fully used", status_code=400)

    if (user.email or "").lower() != invite.email.lower():
        raise AppError("email_mismatch", "Invitation is for a different email", status_code=403)

    # Serialize acceptances per user
    await session.execute(text("SELECT id FROM users WHERE id=:uid FOR UPDATE"), {"uid": user.id})

    org = await session.get(Organization, invite.organization_id)
    if not org or org.deleted_at or org.status != "active":
        raise AppError("org_unavailable", "Organization unavailable", status_code=400)

    existing = (
        await session.execute(
            select(OrganizationMember).where(
                OrganizationMember.organization_id == org.id,
                OrganizationMember.user_id == user.id,
            )
        )
    ).scalar_one_or_none()
    if existing and existing.status == "active":
        raise AppError("already_member", "Already a member of this organization", status_code=409)

    # Member quota
    member_count = (
        await session.execute(
            select(func.count(OrganizationMember.id)).where(
                OrganizationMember.organization_id == org.id,
                OrganizationMember.status == "active",
            )
        )
    ).scalar_one()
    if member_count >= MEMBER_QUOTA:
        raise AppError("quota_exceeded", "Member quota reached for this organization", status_code=409)

    if existing:
        existing.role = invite.role
        existing.status = "active"
        existing.removed_at = None
        existing.joined_at = now
        member = existing
    else:
        member = OrganizationMember(
            organization_id=org.id, user_id=user.id, role=invite.role, status="active"
        )
        session.add(member)
        await session.flush()

    invite.used_count += 1
    await record_audit(
        session, entity_type="organization_invite", entity_id=invite.id, actor_id=user.id,
        action="inv.accepted", organization_id=org.id,
        after={"role": invite.role, "member_id": str(member.id)},
    )
    await session.commit()
    return member