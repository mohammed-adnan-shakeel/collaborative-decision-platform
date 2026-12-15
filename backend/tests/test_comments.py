from tests._helpers import auth, create_org, invite_and_accept, verified_user


def _payload(**kw) -> dict:
    base = {
        "title": "T", "context_md": "c", "options_md": "o",
        "decision_md": "d", "consequences_md": "x", "impact": "medium",
    }
    base.update(kw)
    return base


async def _setup(client, emails, slug):
    owner = await verified_user(client, emails, f"{slug}-o@example.com")
    org_id = await create_org(client, owner, slug)
    member = await invite_and_accept(client, emails, owner, org_id, f"{slug}-m@example.com", "member")
    viewer = await invite_and_accept(client, emails, owner, org_id, f"{slug}-v@example.com", "viewer")
    did = (await client.post(
        f"/api/v1/organizations/{org_id}/decisions", headers=auth(owner), json=_payload()
    )).json()["id"]
    return owner, org_id, member, viewer, did


async def test_member_can_comment(client, emails):
    owner, org_id, member, _, did = await _setup(client, emails, "cm1")
    r = await client.post(
        f"/api/v1/organizations/{org_id}/decisions/{did}/comments",
        headers=auth(member),
        json={"body": "Great idea"},
    )
    assert r.status_code == 201
    assert r.json()["body"] == "Great idea"
    assert r.json()["author"]["full_name"] == "cm1-m"


async def test_viewer_cannot_comment(client, emails):
    owner, org_id, _, viewer, did = await _setup(client, emails, "cv1")
    r = await client.post(
        f"/api/v1/organizations/{org_id}/decisions/{did}/comments",
        headers=auth(viewer),
        json={"body": "hello"},
    )
    assert r.status_code == 403


async def test_thread_reply_and_listing(client, emails):
    owner, org_id, member, _, did = await _setup(client, emails, "cth1")
    r = await client.post(
        f"/api/v1/organizations/{org_id}/decisions/{did}/comments",
        headers=auth(member), json={"body": "parent"},
    )
    parent_id = r.json()["id"]

    r = await client.post(
        f"/api/v1/organizations/{org_id}/decisions/{did}/comments",
        headers=auth(owner),
        json={"body": "reply", "parent_comment_id": parent_id},
    )
    assert r.status_code == 201
    assert r.json()["parent_comment_id"] == parent_id

    r = await client.get(
        f"/api/v1/organizations/{org_id}/decisions/{did}/comments",
        headers=auth(owner),
    )
    comments = r.json()["comments"]
    assert len(comments) == 2
    assert comments[0]["parent_comment_id"] is None
    assert comments[1]["parent_comment_id"] == parent_id


async def test_reply_to_foreign_decision_rejected(client, emails):
    owner = await verified_user(client, emails, "cf-o@example.com")
    org_id = await create_org(client, owner, "cf")
    d1 = (await client.post(
        f"/api/v1/organizations/{org_id}/decisions", headers=auth(owner),
        json=_payload(title="D1"),
    )).json()["id"]
    d2 = (await client.post(
        f"/api/v1/organizations/{org_id}/decisions", headers=auth(owner),
        json=_payload(title="D2"),
    )).json()["id"]
    c1 = (await client.post(
        f"/api/v1/organizations/{org_id}/decisions/{d1}/comments",
        headers=auth(owner), json={"body": "on d1"},
    )).json()["id"]
    r = await client.post(
        f"/api/v1/organizations/{org_id}/decisions/{d2}/comments",
        headers=auth(owner),
        json={"body": "reply to d1 from d2", "parent_comment_id": c1},
    )
    assert r.status_code == 400
    assert r.json()["error"]["code"] == "invalid_parent"


async def test_edit_own_comment(client, emails):
    owner, org_id, member, _, did = await _setup(client, emails, "ce1")
    cid = (await client.post(
        f"/api/v1/organizations/{org_id}/decisions/{did}/comments",
        headers=auth(member), json={"body": "original"},
    )).json()["id"]

    r = await client.patch(
        f"/api/v1/organizations/{org_id}/decisions/{did}/comments/{cid}",
        headers=auth(member), json={"body": "edited"},
    )
    assert r.status_code == 200
    assert r.json()["body"] == "edited"


async def test_non_author_cannot_edit(client, emails):
    owner, org_id, member, _, did = await _setup(client, emails, "cea1")
    cid = (await client.post(
        f"/api/v1/organizations/{org_id}/decisions/{did}/comments",
        headers=auth(member), json={"body": "mine"},
    )).json()["id"]
    r = await client.patch(
        f"/api/v1/organizations/{org_id}/decisions/{did}/comments/{cid}",
        headers=auth(owner), json={"body": "hijack"},
    )
    assert r.status_code == 403


async def test_author_soft_delete_preserves_thread(client, emails):
    owner, org_id, member, _, did = await _setup(client, emails, "cd1")
    pid = (await client.post(
        f"/api/v1/organizations/{org_id}/decisions/{did}/comments",
        headers=auth(member), json={"body": "parent"},
    )).json()["id"]
    (await client.post(
        f"/api/v1/organizations/{org_id}/decisions/{did}/comments",
        headers=auth(owner),
        json={"body": "reply", "parent_comment_id": pid},
    )).json()

    r = await client.delete(
        f"/api/v1/organizations/{org_id}/decisions/{did}/comments/{pid}",
        headers=auth(member),
    )
    assert r.status_code == 200

    # Listing shows both, parent body is null but row persists
    r = await client.get(
        f"/api/v1/organizations/{org_id}/decisions/{did}/comments",
        headers=auth(member),
    )
    comments = r.json()["comments"]
    assert len(comments) == 2
    parent = next(c for c in comments if c["id"] == pid)
    assert parent["is_deleted"] is True
    assert parent["body"] is None
    assert parent["deleted_at"] is not None


async def test_owner_can_delete_others_comment(client, emails):
    owner, org_id, member, _, did = await _setup(client, emails, "cod1")
    cid = (await client.post(
        f"/api/v1/organizations/{org_id}/decisions/{did}/comments",
        headers=auth(member), json={"body": "spam"},
    )).json()["id"]
    r = await client.delete(
        f"/api/v1/organizations/{org_id}/decisions/{did}/comments/{cid}",
        headers=auth(owner),
    )
    assert r.status_code == 200


async def test_empty_body_rejected(client, emails):
    owner, org_id, member, _, did = await _setup(client, emails, "ceb1")
    r = await client.post(
        f"/api/v1/organizations/{org_id}/decisions/{did}/comments",
        headers=auth(member), json={"body": "   "},
    )
    assert r.status_code == 400
    assert r.json()["error"]["code"] == "empty_body"


async def test_body_too_long_rejected(client, emails):
    owner, org_id, member, _, did = await _setup(client, emails, "ctl1")
    r = await client.post(
        f"/api/v1/organizations/{org_id}/decisions/{did}/comments",
        headers=auth(member), json={"body": "x" * 5001},
    )
    assert r.status_code == 422  # Pydantic max_length


async def test_cross_tenant_comment_blocked(client, emails):
    a = await verified_user(client, emails, "cc-a@example.com")
    b = await verified_user(client, emails, "cc-b@example.com")
    org_a = await create_org(client, a, "cca")
    org_b = await create_org(client, b, "ccb")
    did_a = (await client.post(
        f"/api/v1/organizations/{org_a}/decisions", headers=auth(a), json=_payload()
    )).json()["id"]
    r = await client.post(
        f"/api/v1/organizations/{org_b}/decisions/{did_a}/comments",
        headers=auth(b), json={"body": "trespass"},
    )
    assert r.status_code == 404