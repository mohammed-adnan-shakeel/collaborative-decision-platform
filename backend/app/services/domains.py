import hashlib
import logging
import uuid
from datetime import datetime, timedelta, timezone

import dns.resolver
from sqlalchemy import func, select, text
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.domains import email_domain, is_consumer_domain, is_valid_domain, normalize_domain
from app.core.errors import AppError
from app.core.security import generate_opaque_token
from app.models import (
    Organization, OrganizationDomainVerification, OrganizationMember, OrganizationSettings, User,
)
from app.services.audit import record_audit

logger = logging.getLogger(__name__)
CHALLENGE_TTL = timedelta(hours=24)
TXT_PREFIX = "_cdap-verification"
MEMBER_QUOTA = 15
AUTOJOIN_ALLOWED = {"reviewer", "member", "viewer"}


def _txt_name(domain: str) -> str:
    return f"{TXT_PREFIX}.{domain}"


def _hash_txt_value(value: str) -> str:
    return hashlib.sha256(value.encode()).hexdigest()


def _lookup_txt(domain: str) -> list[str]:
    try:
        answers = dns.resolver.resolve(_txt_name(domain), "TXT", lifetime=5)
    except (dns.resolver.NXDOMAIN, dns.resolver.NoAnswer, dns.resolver.NoNameservers,
            dns.resolver.LifetimeTimeout):
        return []
    out: list[str] = []
    for rdata in answers:
        try:
            out.append("".join(s.decode() for s in rdata.strings).strip('"'))
        except Exception:
            continue
    return out


async def create_challenge(
    session: AsyncSession, organization: Organization, actor: User, raw_domain: str,
) -> tuple[OrganizationDomainVerification, str]:
    domain = normalize_domain(raw_domain)
    if not is_valid_domain(domain):
        raise AppError("invalid_domain", "Invalid domain", status_code=400)
    if is_consumer_domain(domain):
        raise AppError("consumer_domain", "Consumer email domains cannot be verified", status_code=400)

    # Reject if another org already owns this domain as verified
    existing_verified = (
        await session.execute(
            select(OrganizationDomainVerification).where(
                func.lower(OrganizationDomainVerification.domain) == domain,
                OrganizationDomainVerification.status == "verified",
                OrganizationDomainVerification.organization_id != organization.id,
            )
        )
    ).scalar_one_or_none()
    if existing_verified:
        raise AppError("domain_taken", "Domain is already verified by another organization", status_code=409)

    # Supersede prior pending challenges for the same org + domain
    now = datetime.now(timezone.utc)
    await session.execute(
        text(
            "UPDATE organization_domain_verifications SET status='expired' "
            "WHERE organization_id=:oid AND lower(domain)=:d AND status='pending'"
        ),
        {"oid": organization.id, "d": domain},
    )

    token = generate_opaque_token(24)
    challenge = OrganizationDomainVerification(
        organization_id=organization.id,
        domain=domain,
        token_hash=_hash_txt_value(token),
        status="pending",
        expires_at=now + CHALLENGE_TTL,
        created_by=actor.id,
    )
    session.add(challenge)
    await session.flush()
    await record_audit(
        session, entity_type="organization_domain_verification", entity_id=challenge.id,
        actor_id=actor.id, action="domain.challenge_created", organization_id=organization.id,
        after={"domain": domain},
    )
    await session.commit()
    return challenge, token


async def verify_challenge(
    session: AsyncSession, organization: Organization, actor: User, challenge_id: uuid.UUID,
) -> OrganizationDomainVerification:
    challenge = (
        await session.execute(
            select(OrganizationDomainVerification).where(
                OrganizationDomainVerification.id == challenge_id,
                OrganizationDomainVerification.organization_id == organization.id,
            )
        )
    ).scalar_one_or_none()
    if not challenge:
        raise AppError("not_found", "Challenge not found", status_code=404)
    if challenge.status != "pending":
        raise AppError("invalid_state", "Challenge is not pending", status_code=400)
    now = datetime.now(timezone.utc)
    if challenge.expires_at < now:
        challenge.status = "expired"
        await session.commit()
        raise AppError("challenge_expired", "Challenge expired", status_code=400)

    # Serialize verifications for the same domain to protect the unique index
    await session.execute(
        text("SELECT id FROM organization_domain_verifications WHERE lower(domain)=:d FOR UPDATE"),
        {"d": challenge.domain},
    )

    # Check DNS
    values = _lookup_txt(challenge.domain)
    if not any(_hash_txt_value(v) == challenge.token_hash for v in values):
        raise AppError("verification_failed", "TXT record not found or invalid", status_code=400)

    # Only one verified owner allowed by unique index; if conflicting, will raise
    challenge.status = "verified"
    challenge.verified_at = now
    organization.verified_domain = challenge.domain
    organization.is_verified_org = True

    await record_audit(
        session, entity_type="organization_domain_verification", entity_id=challenge.id,
        actor_id=actor.id, action="domain.verified", organization_id=organization.id,
        after={"domain": challenge.domain},
    )
    try:
        await session.commit()
    except Exception as exc:
        await session.rollback()
        logger.warning("domain_verify_conflict", extra={"error": str(exc)})
        raise AppError("domain_taken", "Domain is already verified by another organization", status_code=409)
    return challenge


async def remove_domain(
    session: AsyncSession, organization: Organization, actor: User, challenge_id: uuid.UUID,
) -> None:
    challenge = (
        await session.execute(
            select(OrganizationDomainVerification).where(
                OrganizationDomainVerification.id == challenge_id,
                OrganizationDomainVerification.organization_id == organization.id,
            )
        )
    ).scalar_one_or_none()
    if not challenge:
        raise AppError("not_found", "Domain record not found", status_code=404)
    challenge.status = "removed"
    if organization.verified_domain == challenge.domain:
        organization.verified_domain = None
        organization.is_verified_org = False
        settings = await session.get(OrganizationSettings, organization.id)
        if settings:
            settings.auto_join_enabled = False
    await record_audit(
        session, entity_type="organization_domain_verification", entity_id=challenge.id,
        actor_id=actor.id, action="domain.removed", organization_id=organization.id,
    )
    await session.commit()


async def scan_autojoin_for_user(session: AsyncSession, user: User) -> list[uuid.UUID]:
    """Add user to organizations whose verified domain matches their email and have auto-join on."""
    if not user.is_email_verified:
        return []
    dom = email_domain(user.email or "")
    if not dom or is_consumer_domain(dom):
        return []
    rows = (
        await session.execute(
            select(Organization, OrganizationSettings)
            .join(OrganizationSettings, OrganizationSettings.organization_id == Organization.id)
            .where(
                Organization.is_verified_org.is_(True),
                func.lower(Organization.verified_domain) == dom,
                Organization.status == "active",
                Organization.deleted_at.is_(None),
                OrganizationSettings.auto_join_enabled.is_(True),
            )
        )
    ).all()
    joined: list[uuid.UUID] = []
    for org, settings in rows:
        role = settings.auto_join_role if settings.auto_join_role in AUTOJOIN_ALLOWED else "member"
        await session.execute(text("SELECT id FROM users WHERE id=:uid FOR UPDATE"), {"uid": user.id})
        existing = (
            await session.execute(
                select(OrganizationMember).where(
                    OrganizationMember.organization_id == org.id,
                    OrganizationMember.user_id == user.id,
                )
            )
        ).scalar_one_or_none()
        if existing and existing.status == "active":
            continue
        member_count = (
            await session.execute(
                select(func.count(OrganizationMember.id)).where(
                    OrganizationMember.organization_id == org.id,
                    OrganizationMember.status == "active",
                )
            )
        ).scalar_one()
        if member_count >= MEMBER_QUOTA:
            continue
        if existing:
            existing.role = role
            existing.status = "active"
            existing.removed_at = None
            existing.joined_at = datetime.now(timezone.utc)
        else:
            session.add(OrganizationMember(
                organization_id=org.id, user_id=user.id, role=role, status="active",
            ))
        joined.append(org.id)
        await record_audit(
            session, entity_type="organization_member", entity_id=org.id,
            actor_id=user.id, action="domain.autojoin_joined", organization_id=org.id,
            after={"role": role},
        )
    await session.commit()
    return joined