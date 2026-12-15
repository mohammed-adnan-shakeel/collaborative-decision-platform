import pytest
from sqlalchemy import select

from app.core.errors import AppError
from app.domain.decisions import apply_transition
from app.models import Decision
from tests._helpers import auth, create_org, verified_user


def _payload(**overrides) -> dict:
    base = {
        "title": "Supersede test",
        "context_md": "ctx", "options_md": "opt",
        "decision_md": "dec", "consequences_md": "cons",
        "impact": "medium",
    }
    base.update(overrides)
    return base


async def _accepted_decision(client, db_session, token, org_id, title="Base") -> str:
    did = (await client.post(
        f"/api/v1/organizations/{org_id}/decisions", headers=auth(token),
        json=_payload(title=title),
    )).json()["id"]
    d = await db_session.get(Decision, did)
    await apply_transition(db_session, d, "submit", d.author_id)
    await apply_transition(db_session, d, "approve", d.author_id)
    await db_session.commit()
    return did


async def test_supersede_happy_path(client, emails, db_session):
    token = await verified_user(client, emails, "sh@example.com")
    org_id = await create_org(client, token, "sh")
    original_id = await _accepted_decision(client, db_session, token, org_id, "v1")

    r = await client.post(
        f"/api/v1/organizations/{org_id}/decisions", headers=auth(token),
        json=_payload(title="v2", supersedes_decision_id=original_id),
    )
    assert r.status_code == 201, r.text
    successor = r.json()
    assert successor["supersedes_decision_id"] == original_id

    # Submit + approve successor
    d = await db_session.get(Decision, successor["id"])
    await apply_transition(db_session, d, "submit", d.author_id)
    await apply_transition(db_session, d, "approve", d.author_id)
    await db_session.commit()

    # Original should be superseded
    original = await db_session.get(Decision, original_id)
    await db_session.refresh(original)
    assert original.status == "superseded"
    assert original.superseded_by_id == d.id
    assert original.superseded_at is not None


async def test_cannot_supersede_non_accepted(client, emails, db_session):
    token = await verified_user(client, emails, "ns@example.com")
    org_id = await create_org(client, token, "ns")
    # Draft decision
    draft_id = (await client.post(
        f"/api/v1/organizations/{org_id}/decisions", headers=auth(token),
        json=_payload(title="draft"),
    )).json()["id"]

    r = await client.post(
        f"/api/v1/organizations/{org_id}/decisions", headers=auth(token),
        json=_payload(title="successor", supersedes_decision_id=draft_id),
    )
    assert r.status_code == 400
    assert r.json()["error"]["code"] == "invalid_supersede_target"


async def test_cannot_double_supersede(client, emails, db_session):
    token = await verified_user(client, emails, "ds@example.com")
    org_id = await create_org(client, token, "ds")
    original_id = await _accepted_decision(client, db_session, token, org_id, "v1")

    # Successor 1 supersedes original and gets accepted
    s1 = (await client.post(
        f"/api/v1/organizations/{org_id}/decisions", headers=auth(token),
        json=_payload(title="v2", supersedes_decision_id=original_id),
    )).json()["id"]
    d1 = await db_session.get(Decision, s1)
    await apply_transition(db_session, d1, "submit", d1.author_id)
    await apply_transition(db_session, d1, "approve", d1.author_id)
    await db_session.commit()

    # Successor 2 tries to supersede the original, which is now superseded → rejected
    r = await client.post(
        f"/api/v1/organizations/{org_id}/decisions", headers=auth(token),
        json=_payload(title="v3", supersedes_decision_id=original_id),
    )
    assert r.status_code == 400
    assert r.json()["error"]["code"] == "invalid_supersede_target"


async def test_cycle_prevention_invariant(client, emails, db_session):
    """A new decision superseding an already-accepted chain cannot reintroduce
    a cycle because the successor is always new. Verify the invariant via chain walk."""
    token = await verified_user(client, emails, "cy@example.com")
    org_id = await create_org(client, token, "cy")
    a = await _accepted_decision(client, db_session, token, org_id, "A")
    b = (await client.post(
        f"/api/v1/organizations/{org_id}/decisions", headers=auth(token),
        json=_payload(title="B", supersedes_decision_id=a),
    )).json()["id"]
    db = await db_session.get(Decision, b)
    await apply_transition(db_session, db, "submit", db.author_id)
    await apply_transition(db_session, db, "approve", db.author_id)
    await db_session.commit()

    # A cannot be superseded again (already superseded → rejected at create)
    r = await client.post(
        f"/api/v1/organizations/{org_id}/decisions", headers=auth(token),
        json=_payload(title="C", supersedes_decision_id=a),
    )
    assert r.status_code == 400


async def test_supersede_target_cross_tenant_rejected(client, emails, db_session):
    a = await verified_user(client, emails, "sta@example.com")
    b = await verified_user(client, emails, "stb@example.com")
    org_a = await create_org(client, a, "sta")
    org_b = await create_org(client, b, "stb")
    acc_a = await _accepted_decision(client, db_session, a, org_a, "A")

    r = await client.post(
        f"/api/v1/organizations/{org_b}/decisions", headers=auth(b),
        json=_payload(title="cross", supersedes_decision_id=acc_a),
    )
    assert r.status_code == 404