from sqlalchemy import select

from app.domain.decisions import apply_transition
from app.models import Decision
from tests._helpers import auth, create_org, verified_user


def _payload(**kw) -> dict:
    base = {
        "title": "Public decision", "context_md": "ctx", "options_md": "opts",
        "decision_md": "decided", "consequences_md": "cons", "impact": "high",
    }
    base.update(kw)
    return base


async def _accepted(client, emails, slug):
    owner = await verified_user(client, emails, f"{slug}-o@example.com")
    org_id = await create_org(client, owner, slug, name=f"Public Org {slug}")
    r = await client.post(
        f"/api/v1/organizations/{org_id}/decisions", headers=auth(owner),
        json=_payload(),
    )
    did = r.json()["id"]
    await client.post(
        f"/api/v1/organizations/{org_id}/decisions/{did}/submit", headers=auth(owner)
    )
    # Drive accept via domain directly
    from app.models import Decision
    # use HTTP session - get fresh from db
    return owner, org_id, did


async def _force_accept(client, emails, db_session, owner, did):
    d = await db_session.get(Decision, did)
    # If still in_review, approve via domain
    if d.status == "in_review":
        await apply_transition(db_session, d, "approve", d.author_id)
        await db_session.commit()


async def test_publish_and_fetch_public(client, emails, db_session):
    owner, org_id, did = await _accepted(client, emails, "pub1")
    await _force_accept(client, emails, db_session, owner, did)

    r = await client.post(
        f"/api/v1/organizations/{org_id}/decisions/{did}/publish",
        headers=auth(owner),
    )
    assert r.status_code == 200, r.text
    slug = r.json()["public_slug"]
    assert r.json()["is_public"] is True
    assert len(slug) >= 20

    # Fetch public (unauthenticated - drop auth header)
    r = await client.get(f"/api/v1/public/decisions/{slug}")
    assert r.status_code == 200
    body = r.json()
    assert body["title"] == "Public decision"
    assert body["status"] == "accepted"
    assert body["organization"]["name"] == "Public Org pub1"
    assert "Public Org" in body["organization"]["name"]
    assert body["author"]["full_name"] == "pub1-o"
    # No internal IDs exposed
    assert "organization_id" not in body
    assert "author_id" not in body
    assert "id" not in body
    assert r.headers.get("cache-control") == "no-store"


async def test_revoke_public(client, emails, db_session):
    owner, org_id, did = await _accepted(client, emails, "pub2")
    await _force_accept(client, emails, db_session, owner, did)
    slug = (await client.post(
        f"/api/v1/organizations/{org_id}/decisions/{did}/publish",
        headers=auth(owner),
    )).json()["public_slug"]

    r = await client.delete(
        f"/api/v1/organizations/{org_id}/decisions/{did}/publish",
        headers=auth(owner),
    )
    assert r.status_code == 200
    assert r.json()["is_public"] is False

    r = await client.get(f"/api/v1/public/decisions/{slug}")
    assert r.status_code == 404


async def test_republish_after_revoke(client, emails, db_session):
    owner, org_id, did = await _accepted(client, emails, "pub3")
    await _force_accept(client, emails, db_session, owner, did)
    slug1 = (await client.post(
        f"/api/v1/organizations/{org_id}/decisions/{did}/publish",
        headers=auth(owner),
    )).json()["public_slug"]
    await client.delete(
        f"/api/v1/organizations/{org_id}/decisions/{did}/publish",
        headers=auth(owner),
    )
    r = await client.post(
        f"/api/v1/organizations/{org_id}/decisions/{did}/publish",
        headers=auth(owner),
    )
    assert r.status_code == 200
    assert r.json()["public_slug"] == slug1  # same slug retained


async def test_cannot_publish_draft(client, emails):
    owner = await verified_user(client, emails, "pd@example.com")
    org_id = await create_org(client, owner, "pd")
    did = (await client.post(
        f"/api/v1/organizations/{org_id}/decisions", headers=auth(owner), json=_payload()
    )).json()["id"]
    r = await client.post(
        f"/api/v1/organizations/{org_id}/decisions/{did}/publish",
        headers=auth(owner),
    )
    assert r.status_code == 409
    assert r.json()["error"]["code"] == "not_accepted"


async def test_non_owner_cannot_publish(client, emails, db_session):
    from tests._helpers import invite_and_accept
    owner = await verified_user(client, emails, "np-o@example.com")
    org_id = await create_org(client, owner, "np")
    member = await invite_and_accept(client, emails, owner, org_id, "np-m@example.com", "member")
    did = (await client.post(
        f"/api/v1/organizations/{org_id}/decisions", headers=auth(owner), json=_payload()
    )).json()["id"]
    await client.post(
        f"/api/v1/organizations/{org_id}/decisions/{did}/submit", headers=auth(owner)
    )
    await _force_accept(client, emails, db_session, owner, did)

    r = await client.post(
        f"/api/v1/organizations/{org_id}/decisions/{did}/publish",
        headers=auth(member),
    )
    assert r.status_code == 403


async def test_cross_tenant_publish_blocked(client, emails, db_session):
    a = await verified_user(client, emails, "pt-a@example.com")
    b = await verified_user(client, emails, "pt-b@example.com")
    org_a = await create_org(client, a, "pta")
    org_b = await create_org(client, b, "ptb")
    did_a = (await client.post(
        f"/api/v1/organizations/{org_a}/decisions", headers=auth(a), json=_payload()
    )).json()["id"]
    await client.post(
        f"/api/v1/organizations/{org_a}/decisions/{did_a}/submit", headers=auth(a)
    )
    await _force_accept(client, emails, db_session, a, did_a)

    r = await client.post(
        f"/api/v1/organizations/{org_b}/decisions/{did_a}/publish",
        headers=auth(b),
    )
    assert r.status_code == 404


async def test_suspended_org_blocks_public(client, emails, db_session):
    owner, org_id, did = await _accepted(client, emails, "pub4")
    await _force_accept(client, emails, db_session, owner, did)
    slug = (await client.post(
        f"/api/v1/organizations/{org_id}/decisions/{did}/publish",
        headers=auth(owner),
    )).json()["public_slug"]

    await client.post(
        f"/api/v1/organizations/{org_id}/suspend", headers=auth(owner)
    )
    r = await client.get(f"/api/v1/public/decisions/{slug}")
    assert r.status_code == 404

    await client.post(
        f"/api/v1/organizations/{org_id}/restore", headers=auth(owner)
    )
    r = await client.get(f"/api/v1/public/decisions/{slug}")
    assert r.status_code == 200


async def test_public_excludes_comments_and_reviews(client, emails, db_session):
    from tests._helpers import invite_and_accept
    owner, org_id, did = await _accepted(client, emails, "pub5")
    reviewer = await invite_and_accept(client, emails, owner, org_id, "pub5-r@example.com", "reviewer")
    # Comment on decision
    await client.post(
        f"/api/v1/organizations/{org_id}/decisions/{did}/comments",
        headers=auth(owner), json={"body": "internal note"},
    )
    await _force_accept(client, emails, db_session, owner, did)
    slug = (await client.post(
        f"/api/v1/organizations/{org_id}/decisions/{did}/publish",
        headers=auth(owner),
    )).json()["public_slug"]

    r = await client.get(f"/api/v1/public/decisions/{slug}")
    body = r.json()
    # No comments, reviews, audit fields
    for forbidden in ("comments", "reviews", "audit_logs", "comments_list"):
        assert forbidden not in body
    # No member info
    assert "members" not in body