import json

from app.domain.decisions import apply_transition
from app.models import Decision
from tests._helpers import auth, create_org, invite_and_accept, verified_user


def _payload(**kw) -> dict:
    base = {
        "title": "Export test",
        "context_md": "We need a DB.",
        "options_md": "- Postgres\n- MySQL",
        "decision_md": "Use PostgreSQL.",
        "consequences_md": "Ops must learn Postgres.",
        "impact": "high",
        "tags": ["database", "postgres"],
    }
    base.update(kw)
    return base


async def _submitted_decision(client, emails, slug):
    owner = await verified_user(client, emails, f"{slug}-o@example.com")
    org_id = await create_org(client, owner, slug)
    did = (await client.post(
        f"/api/v1/organizations/{org_id}/decisions", headers=auth(owner), json=_payload()
    )).json()["id"]
    await client.post(
        f"/api/v1/organizations/{org_id}/decisions/{did}/submit", headers=auth(owner)
    )
    return owner, org_id, did


async def test_markdown_export(client, emails):
    owner, org_id, did = await _submitted_decision(client, emails, "exp1")
    r = await client.get(
        f"/api/v1/organizations/{org_id}/decisions/{did}/export?format=markdown",
        headers=auth(owner),
    )
    assert r.status_code == 200
    assert r.headers["content-type"].startswith("text/markdown")
    assert "attachment" in r.headers["content-disposition"]
    body = r.text
    assert "# [DEC-0001] Export test" in body
    assert "## Context" in body
    assert "We need a DB." in body
    assert "## Decision" in body
    assert "Use PostgreSQL." in body
    assert "**Impact:** high" in body
    assert "**Tags:** `database`, `postgres`" in body


async def test_json_export_schema_versioned(client, emails):
    owner, org_id, did = await _submitted_decision(client, emails, "exp2")
    r = await client.get(
        f"/api/v1/organizations/{org_id}/decisions/{did}/export?format=json",
        headers=auth(owner),
    )
    assert r.status_code == 200
    assert r.headers["content-type"].startswith("application/json")
    data = json.loads(r.text)
    assert data["schema_version"] == "cdap.decision.export.v1"
    assert "exported_at" in data
    assert data["decision"]["title"] == "Export test"
    assert data["decision"]["impact"] == "high"
    assert data["decision"]["tags"] == ["database", "postgres"]
    assert len(data["versions"]) == 1
    assert data["versions"][0]["version_number"] == 1


async def test_export_includes_multiple_versions(client, emails, db_session):
    owner, org_id, did = await _submitted_decision(client, emails, "exp3")
    d = await db_session.get(Decision, did)
    await apply_transition(db_session, d, "request_changes", d.author_id, "revise")
    await db_session.commit()
    await client.patch(
        f"/api/v1/organizations/{org_id}/decisions/{did}",
        headers=auth(owner),
        json={"expected_version": d.version_lock, "title": "Updated title"},
    )
    await client.post(
        f"/api/v1/organizations/{org_id}/decisions/{did}/submit", headers=auth(owner)
    )
    r = await client.get(
        f"/api/v1/organizations/{org_id}/decisions/{did}/export?format=json",
        headers=auth(owner),
    )
    data = json.loads(r.text)
    assert len(data["versions"]) == 2
    by_num = {v["version_number"]: v for v in data["versions"]}
    assert by_num[1]["content_snapshot"]["title"] == "Export test"
    assert by_num[2]["content_snapshot"]["title"] == "Updated title"


async def test_export_authorization_non_member_blocked(client, emails):
    owner = await verified_user(client, emails, "ea-o@example.com")
    other = await verified_user(client, emails, "ea-x@example.com")
    org_id = await create_org(client, owner, "ea")
    did = (await client.post(
        f"/api/v1/organizations/{org_id}/decisions", headers=auth(owner), json=_payload()
    )).json()["id"]
    r = await client.get(
        f"/api/v1/organizations/{org_id}/decisions/{did}/export?format=json",
        headers=auth(other),
    )
    assert r.status_code == 404


async def test_export_invalid_format(client, emails):
    owner = await verified_user(client, emails, "ef@example.com")
    org_id = await create_org(client, owner, "ef")
    did = (await client.post(
        f"/api/v1/organizations/{org_id}/decisions", headers=auth(owner), json=_payload()
    )).json()["id"]
    r = await client.get(
        f"/api/v1/organizations/{org_id}/decisions/{did}/export?format=xml",
        headers=auth(owner),
    )
    assert r.status_code == 400
    assert r.json()["error"]["code"] == "invalid_format"


async def test_export_viewer_permission(client, emails):
    owner = await verified_user(client, emails, "ev-o@example.com")
    org_id = await create_org(client, owner, "ev")
    viewer = await invite_and_accept(client, emails, owner, org_id, "ev-v@example.com", "viewer")
    did = (await client.post(
        f"/api/v1/organizations/{org_id}/decisions", headers=auth(owner), json=_payload()
    )).json()["id"]
    # Viewer HAS VIEW_DECISIONS permission, so export should work
    r = await client.get(
        f"/api/v1/organizations/{org_id}/decisions/{did}/export?format=json",
        headers=auth(viewer),
    )
    assert r.status_code == 200