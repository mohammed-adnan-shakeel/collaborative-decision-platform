import pytest

from app.core.errors import AppError
from app.domain.decisions import apply_transition
from tests._helpers import auth, create_org, invite_and_accept, verified_user


def _payload(**overrides) -> dict:
    base = {
        "title": "Adopt PostgreSQL",
        "context_md": "We need a relational DB.",
        "options_md": "- Postgres\n- MySQL",
        "decision_md": "We will use PostgreSQL 16.",
        "consequences_md": "Team must learn Postgres ops.",
        "impact": "high",
        "tags": ["database", "postgres"],
    }
    base.update(overrides)
    return base


async def test_create_decision_sequence_and_defaults(client, emails):
    token = await verified_user(client, emails, "c1@example.com")
    org_id = await create_org(client, token, "c1")
    r = await client.post(
        f"/api/v1/organizations/{org_id}/decisions", headers=auth(token), json=_payload()
    )
    assert r.status_code == 201, r.text
    d = r.json()
    assert d["status"] == "draft"
    assert d["sequence_num"] == 1
    assert d["impact"] == "high"
    assert set(d["tags"]) == {"database", "postgres"}
    assert d["current_version"] == 0
    assert d["version_lock"] == 0

    r = await client.post(
        f"/api/v1/organizations/{org_id}/decisions", headers=auth(token),
        json=_payload(title="Second decision"),
    )
    assert r.json()["sequence_num"] == 2


async def test_viewer_cannot_create(client, emails):
    owner = await verified_user(client, emails, "vowner@example.com")
    org_id = await create_org(client, owner, "vorg")
    viewer = await invite_and_accept(client, emails, owner, org_id, "viewer@example.com", "viewer")
    r = await client.post(
        f"/api/v1/organizations/{org_id}/decisions", headers=auth(viewer), json=_payload()
    )
    assert r.status_code == 403


async def test_member_can_create_but_not_edit_other(client, emails):
    owner = await verified_user(client, emails, "mo@example.com")
    org_id = await create_org(client, owner, "morg")
    member = await invite_and_accept(client, emails, owner, org_id, "m@example.com", "member")

    r = await client.post(
        f"/api/v1/organizations/{org_id}/decisions", headers=auth(owner), json=_payload()
    )
    did = r.json()["id"]

    r = await client.patch(
        f"/api/v1/organizations/{org_id}/decisions/{did}", headers=auth(member),
        json={"expected_version": 0, "title": "Hijack"},
    )
    assert r.status_code == 403


async def test_owner_can_edit_others_draft_only_when_policy_enabled(client, emails):
    owner = await verified_user(client, emails, "eo@example.com")
    org_id = await create_org(client, owner, "eorg")
    member = await invite_and_accept(client, emails, owner, org_id, "em@example.com", "member")
    r = await client.post(
        f"/api/v1/organizations/{org_id}/decisions", headers=auth(member), json=_payload()
    )
    did = r.json()["id"]

    # Default policy off
    r = await client.patch(
        f"/api/v1/organizations/{org_id}/decisions/{did}", headers=auth(owner),
        json={"expected_version": 0, "title": "New title"},
    )
    assert r.status_code == 403

    # Enable policy
    r = await client.patch(
        f"/api/v1/organizations/{org_id}/settings", headers=auth(owner),
        json={"allow_owner_edit_others_draft": True},
    )
    assert r.status_code == 200

    r = await client.patch(
        f"/api/v1/organizations/{org_id}/decisions/{did}", headers=auth(owner),
        json={"expected_version": 0, "title": "New title"},
    )
    assert r.status_code == 200
    assert r.json()["title"] == "New title"


async def test_patch_requires_expected_version_match(client, emails):
    token = await verified_user(client, emails, "pv@example.com")
    org_id = await create_org(client, token, "pvorg")
    did = (await client.post(
        f"/api/v1/organizations/{org_id}/decisions", headers=auth(token), json=_payload()
    )).json()["id"]

    # First edit bumps version_lock to 1
    r = await client.patch(
        f"/api/v1/organizations/{org_id}/decisions/{did}", headers=auth(token),
        json={"expected_version": 0, "title": "v1"},
    )
    assert r.status_code == 200
    assert r.json()["version_lock"] == 1

    # Re-using stale expected_version fails
    r = await client.patch(
        f"/api/v1/organizations/{org_id}/decisions/{did}", headers=auth(token),
        json={"expected_version": 0, "title": "stale"},
    )
    assert r.status_code == 409
    assert r.json()["error"]["code"] == "version_conflict"


async def test_patch_rejected_when_not_draft(client, emails, db_session):
    token = await verified_user(client, emails, "nd@example.com")
    org_id = await create_org(client, token, "ndorg")
    did = (await client.post(
        f"/api/v1/organizations/{org_id}/decisions", headers=auth(token), json=_payload()
    )).json()["id"]

    # Submit → in_review
    r = await client.post(
        f"/api/v1/organizations/{org_id}/decisions/{did}/submit", headers=auth(token)
    )
    assert r.status_code == 200
    # Try to edit → 409
    r = await client.patch(
        f"/api/v1/organizations/{org_id}/decisions/{did}", headers=auth(token),
        json={"expected_version": 1, "title": "Should fail"},
    )
    assert r.status_code == 409


async def test_delete_draft_soft(client, emails):
    token = await verified_user(client, emails, "dl@example.com")
    org_id = await create_org(client, token, "dlo")
    did = (await client.post(
        f"/api/v1/organizations/{org_id}/decisions", headers=auth(token), json=_payload()
    )).json()["id"]

    r = await client.delete(
        f"/api/v1/organizations/{org_id}/decisions/{did}", headers=auth(token)
    )
    assert r.status_code == 200

    # No longer visible
    r = await client.get(
        f"/api/v1/organizations/{org_id}/decisions/{did}", headers=auth(token)
    )
    assert r.status_code == 404


async def test_list_filters_and_sort(client, emails):
    token = await verified_user(client, emails, "ls@example.com")
    org_id = await create_org(client, token, "lso")
    for i, (title, impact, tags) in enumerate([
        ("Alpha", "low", ["a"]),
        ("Beta", "high", ["b"]),
        ("Gamma", "medium", ["a", "b"]),
    ]):
        r = await client.post(
            f"/api/v1/organizations/{org_id}/decisions", headers=auth(token),
            json=_payload(title=title, impact=impact, tags=tags),
        )
        assert r.status_code == 201

    r = await client.get(
        f"/api/v1/organizations/{org_id}/decisions?impact=high", headers=auth(token)
    )
    assert [d["title"] for d in r.json()["decisions"]] == ["Beta"]

    r = await client.get(
        f"/api/v1/organizations/{org_id}/decisions?tag=a", headers=auth(token)
    )
    assert {d["title"] for d in r.json()["decisions"]} == {"Alpha", "Gamma"}

    r = await client.get(
        f"/api/v1/organizations/{org_id}/decisions?sort=sequence_num_asc&limit=2&offset=1",
        headers=auth(token),
    )
    body = r.json()
    assert body["total"] == 3
    assert [d["sequence_num"] for d in body["decisions"]] == [2, 3]


async def test_cross_tenant_decision_access_blocked(client, emails):
    a = await verified_user(client, emails, "cxa@example.com")
    b = await verified_user(client, emails, "cxb@example.com")
    org_a = await create_org(client, a, "cxa")
    org_b = await create_org(client, b, "cxb")
    did = (await client.post(
        f"/api/v1/organizations/{org_a}/decisions", headers=auth(a), json=_payload()
    )).json()["id"]

    r = await client.get(
        f"/api/v1/organizations/{org_b}/decisions/{did}", headers=auth(b)
    )
    assert r.status_code == 404

    r = await client.patch(
        f"/api/v1/organizations/{org_b}/decisions/{did}", headers=auth(b),
        json={"expected_version": 0, "title": "Hijack"},
    )
    assert r.status_code == 404

    r = await client.post(
        f"/api/v1/organizations/{org_b}/decisions/{did}/submit", headers=auth(b)
    )
    assert r.status_code == 404