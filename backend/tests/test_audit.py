from tests._helpers import auth, create_org, invite_and_accept, verified_user


def _payload(**kw) -> dict:
    base = {
        "title": "T", "context_md": "c", "options_md": "o",
        "decision_md": "d", "consequences_md": "x", "impact": "medium",
    }
    base.update(kw)
    return base


async def test_owner_can_view_audit(client, emails):
    owner = await verified_user(client, emails, "aud-o@example.com")
    org_id = await create_org(client, owner, "aud")
    r = await client.get(f"/api/v1/organizations/{org_id}/audit", headers=auth(owner))
    assert r.status_code == 200
    body = r.json()
    assert body["total"] >= 1  # at least org.created
    assert any(e["action"] == "org.created" for e in body["entries"])


async def test_member_cannot_view_audit(client, emails):
    owner = await verified_user(client, emails, "aud2-o@example.com")
    org_id = await create_org(client, owner, "aud2")
    member = await invite_and_accept(client, emails, owner, org_id, "aud2-m@example.com", "member")
    r = await client.get(f"/api/v1/organizations/{org_id}/audit", headers=auth(member))
    assert r.status_code == 403


async def test_viewer_cannot_view_audit(client, emails):
    owner = await verified_user(client, emails, "aud3-o@example.com")
    org_id = await create_org(client, owner, "aud3")
    viewer = await invite_and_accept(client, emails, owner, org_id, "aud3-v@example.com", "viewer")
    r = await client.get(f"/api/v1/organizations/{org_id}/audit", headers=auth(viewer))
    assert r.status_code == 403


async def test_reviewer_default_cannot_view_audit(client, emails):
    owner = await verified_user(client, emails, "aud4-o@example.com")
    org_id = await create_org(client, owner, "aud4")
    reviewer = await invite_and_accept(client, emails, owner, org_id, "aud4-r@example.com", "reviewer")
    r = await client.get(f"/api/v1/organizations/{org_id}/audit", headers=auth(reviewer))
    assert r.status_code == 403


async def test_reviewer_can_view_audit_when_policy_enabled(client, emails):
    owner = await verified_user(client, emails, "aud5-o@example.com")
    org_id = await create_org(client, owner, "aud5")
    reviewer = await invite_and_accept(client, emails, owner, org_id, "aud5-r@example.com", "reviewer")
    r = await client.patch(
        f"/api/v1/organizations/{org_id}/settings",
        headers=auth(owner),
        json={"allow_reviewer_audit_view": True},
    )
    assert r.status_code == 200
    r = await client.get(f"/api/v1/organizations/{org_id}/audit", headers=auth(reviewer))
    assert r.status_code == 200


async def test_audit_filter_by_action_and_entity_type(client, emails):
    owner = await verified_user(client, emails, "aud6-o@example.com")
    org_id = await create_org(client, owner, "aud6")
    await client.post(
        f"/api/v1/organizations/{org_id}/decisions",
        headers=auth(owner),
        json=_payload(),
    )
    r = await client.get(
        f"/api/v1/organizations/{org_id}/audit?entity_type=decision&action=decision.created",
        headers=auth(owner),
    )
    assert r.status_code == 200
    entries = r.json()["entries"]
    assert entries
    assert all(e["entity_type"] == "decision" for e in entries)
    assert all(e["action"] == "decision.created" for e in entries)


async def test_audit_contains_review_and_transition_events(client, emails):
    owner = await verified_user(client, emails, "aud7-o@example.com")
    org_id = await create_org(client, owner, "aud7")
    reviewer = await invite_and_accept(client, emails, owner, org_id, "aud7-r@example.com", "reviewer")

    did = (await client.post(
        f"/api/v1/organizations/{org_id}/decisions", headers=auth(owner), json=_payload()
    )).json()["id"]
    r = await client.post(
        f"/api/v1/organizations/{org_id}/decisions/{did}/submit", headers=auth(owner)
    )
    ver = r.json()["current_version"]
    await client.post(
        f"/api/v1/organizations/{org_id}/decisions/{did}/reviews",
        headers=auth(reviewer),
        json={"decision_version": ver, "verdict": "approve"},
    )

    r = await client.get(f"/api/v1/organizations/{org_id}/audit?limit=200", headers=auth(owner))
    actions = {e["action"] for e in r.json()["entries"]}
    assert "review.submitted" in actions
    assert "decision.approve" in actions
    assert "decision.submit" in actions
    assert "decision.created" in actions


async def test_cross_tenant_audit_blocked(client, emails):
    a = await verified_user(client, emails, "aud8-a@example.com")
    b = await verified_user(client, emails, "aud8-b@example.com")
    org_a = await create_org(client, a, "aud8a")
    await create_org(client, b, "aud8b")
    r = await client.get(f"/api/v1/organizations/{org_a}/audit", headers=auth(b))
    assert r.status_code == 404