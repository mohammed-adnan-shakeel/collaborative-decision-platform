import uuid

import pytest
from sqlalchemy import text, update
from sqlalchemy.exc import IntegrityError

from app.models import AuditLog, Organization, OrganizationMember, User


async def _make_user(session, email="a@example.com"):
    u = User(email=email, full_name="A", is_email_verified=True)
    session.add(u)
    await session.flush()
    return u


async def test_user_email_unique_case_insensitive(db_session):
    await _make_user(db_session, "Dup@Example.com")
    await db_session.commit()
    with pytest.raises(IntegrityError):
        db_session.add(User(email="dup@example.com", full_name="B"))
        await db_session.flush()


async def test_org_member_unique(db_session):
    u = await _make_user(db_session)
    org = Organization(name="Org", slug="org", created_by=u.id)
    db_session.add(org)
    await db_session.flush()
    db_session.add(OrganizationMember(organization_id=org.id, user_id=u.id, role="owner"))
    await db_session.flush()
    with pytest.raises(IntegrityError):
        db_session.add(OrganizationMember(organization_id=org.id, user_id=u.id, role="member"))
        await db_session.flush()


async def test_member_role_check(db_session):
    u = await _make_user(db_session)
    org = Organization(name="Org2", slug="org2", created_by=u.id)
    db_session.add(org)
    await db_session.flush()
    with pytest.raises(IntegrityError):
        db_session.add(OrganizationMember(organization_id=org.id, user_id=u.id, role="admin"))
        await db_session.flush()


async def test_audit_log_append_only(db_session):
    u = await _make_user(db_session)
    entry = AuditLog(entity_type="user", entity_id=u.id, action="created")
    db_session.add(entry)
    await db_session.flush()
    with pytest.raises(Exception):
        async with db_session.begin_nested():
            await db_session.execute(
                update(AuditLog).where(AuditLog.id == entry.id).values(action="tampered")
            )


async def test_audit_log_delete_blocked(db_session):
    entry = AuditLog(entity_type="x", action="created")
    db_session.add(entry)
    await db_session.flush()
    with pytest.raises(Exception):
        async with db_session.begin_nested():
            await db_session.execute(
                text("DELETE FROM audit_logs WHERE id = :id"), {"id": entry.id}
            )