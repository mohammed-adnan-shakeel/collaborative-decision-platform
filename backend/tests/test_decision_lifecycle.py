import pytest
from sqlalchemy import select

from app.core.errors import AppError
from app.domain.decisions import apply_transition
from app.models import Decision
from tests._helpers import auth, create_org, invite_and_accept, verified_user


def _payload(**overrides) -> dict:
    base = {
        "title": "Decide",
        "context_md": "ctx", "options_md": "opt",
        "decision_md": "dec", "consequences_md": "cons",
        "impact": "medium",
    }
    base.update(overrides)
    return base


async def _new_decision(client, token, org_id, **kwargs) -> str:
    r = await client.post(
        f"/api/v1/organizations/{org_id}/decisions", headers=auth(token),
        json=_payload(**kwargs),
    )
    assert r.status_code == 201, r.text
    return r.json()["id"]


async def test_submit_creates_version_snapshot(client, emails):
    token = await verified_user(client, emails, "sv@example.com")
    org_id = await create_org(client, token, "sv")
    did = await _new_decision(client, token, org_id)

    r = await client.post(
        f"/api/v1/organizations/{org_id}/decisions/{did}/submit", headers=auth(token)
    )
    assert r.status_code == 200
    body = r.json()
    assert body["status"] == "in_review"
    assert body["current_version"] == 1
    assert body["submitted_at"] is not None
    assert body["version_lock"] == 1

    r = await client.get(
        f"/api/v1/organizations/{org_id}/decisions/{did}/versions", headers=auth(token)
    )
    assert r.status_code == 200
    versions = r.json()["versions"]
    assert len(versions) == 1
    assert versions[0]["version_number"] == 1
    assert versions[0]["content_snapshot"]["title"] == "Decide"
    assert versions[0]["change_reason"] == "submitted"


async def test_submit_requires_all_fields(client, emails):
    token = await verified_user(client, emails, "rf@example.com")
    org_id = await create_org(client, token, "rf")
    did = await _new_decision(client, token, org_id, context_md="", options_md="")
    r = await client.post(
        f"/api/v1/organizations/{org_id}/decisions/{did}/submit", headers=auth(token)
    )
    assert r.status_code == 400
    assert r.json()["error"]["code"] == "incomplete_decision"
    assert "context_md" in r.json()["error"]["details"]["missing"]


async def test_invalid_transitions_rejected(client, emails):
    token = await verified_user(client, emails, "it@example.com")
    org_id = await create_org(client, token, "it")
    did = await _new_decision(client, token, org_id)

    # Cannot submit twice (second submit is not a valid transition from in_review)
    r = await client.post(
        f"/api/v1/organizations/{org_id}/decisions/{did}/submit", headers=auth(token)
    )
    assert r.status_code == 200
    r = await client.post(
        f"/api/v1/organizations/{org_id}/decisions/{did}/submit", headers=auth(token)
    )
    assert r.status_code == 409
    assert r.json()["error"]["code"] == "invalid_transition"


async def test_approve_reject_request_changes_via_domain(client, emails, db_session):
    token = await verified_user(client, emails, "dn@example.com")
    org_id = await create_org(client, token, "dn")
    did = await _new_decision(client, token, org_id)

    # Manually drive the state machine to keep Phase 4 self-contained
    decision = await db_session.get(Decision, did)

    await apply_transition(db_session, decision, "submit", decision.author_id)
    await db_session.commit()
    assert decision.status == "in_review"

    await apply_transition(db_session, decision, "request_changes", decision.author_id, "needs work")
    await db_session.commit()
    assert decision.status == "draft"

    # Now content becomes editable again
    r = await client.patch(
        f"/api/v1/organizations/{org_id}/decisions/{did}", headers=auth(token),
        json={"expected_version": decision.version_lock, "title": "Revised"},
    )
    assert r.status_code == 200

    await apply_transition(db_session, decision, "submit", decision.author_id)
    await db_session.commit()
    assert decision.current_version == 2

    await apply_transition(db_session, decision, "approve", decision.author_id)
    await db_session.commit()
    assert decision.status == "accepted"
    assert decision.accepted_at is not None

    # Attempting to reject an accepted decision → invalid
    with pytest.raises(AppError) as exc_info:
        await apply_transition(db_session, decision, "reject", decision.author_id, "no")
    assert exc_info.value.code == "invalid_transition"


async def test_reject_preserves_reason_and_terminal_state(client, emails, db_session):
    token = await verified_user(client, emails, "rj@example.com")
    org_id = await create_org(client, token, "rj")
    did = await _new_decision(client, token, org_id)
    decision = await db_session.get(Decision, did)

    await apply_transition(db_session, decision, "submit", decision.author_id)
    await apply_transition(db_session, decision, "reject", decision.author_id, "Out of scope for Q1")
    await db_session.commit()

    r = await client.get(
        f"/api/v1/organizations/{org_id}/decisions/{did}", headers=auth(token)
    )
    body = r.json()
    assert body["status"] == "rejected"
    assert body["rejection_reason"] == "Out of scope for Q1"
    assert body["rejected_at"] is not None

    # Rejected is terminal for normal transitions
    with pytest.raises(AppError):
        await apply_transition(db_session, decision, "approve", decision.author_id)


async def test_version_history_preserved_across_resubmits(client, emails, db_session):
    token = await verified_user(client, emails, "vh@example.com")
    org_id = await create_org(client, token, "vh")
    did = await _new_decision(client, token, org_id, title="Original")
    d = await db_session.get(Decision, did)

    await apply_transition(db_session, d, "submit", d.author_id)
    await db_session.commit()
    await apply_transition(db_session, d, "request_changes", d.author_id, "tweak")
    await db_session.commit()
    d.title = "Revised title"
    await db_session.commit()
    await apply_transition(db_session, d, "submit", d.author_id)
    await db_session.commit()

    r = await client.get(
        f"/api/v1/organizations/{org_id}/decisions/{did}/versions", headers=auth(token)
    )
    versions = r.json()["versions"]
    assert len(versions) == 2
    by_num = {v["version_number"]: v for v in versions}
    assert by_num[1]["content_snapshot"]["title"] == "Original"
    assert by_num[2]["content_snapshot"]["title"] == "Revised title"

    # Fetch individual version
    r = await client.get(
        f"/api/v1/organizations/{org_id}/decisions/{did}/versions/1", headers=auth(token)
    )
    assert r.status_code == 200
    assert r.json()["content_snapshot"]["title"] == "Original"

    r = await client.get(
        f"/api/v1/organizations/{org_id}/decisions/{did}/versions/99", headers=auth(token)
    )
    assert r.status_code == 404


async def test_accepted_decision_immutable(client, emails, db_session):
    token = await verified_user(client, emails, "imm@example.com")
    org_id = await create_org(client, token, "imm")
    did = await _new_decision(client, token, org_id)
    d = await db_session.get(Decision, did)
    await apply_transition(db_session, d, "submit", d.author_id)
    await apply_transition(db_session, d, "approve", d.author_id)
    await db_session.commit()

    r = await client.patch(
        f"/api/v1/organizations/{org_id}/decisions/{did}", headers=auth(token),
        json={"expected_version": d.version_lock, "title": "Changed"},
    )
    assert r.status_code == 409
    assert r.json()["error"]["code"] == "invalid_state"