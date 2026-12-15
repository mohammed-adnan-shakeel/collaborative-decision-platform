from tests._helpers import auth, create_org, verified_user


def _payload(**overrides) -> dict:
    base = {
        "title": "Size test",
        "context_md": "ctx", "options_md": "opt",
        "decision_md": "dec", "consequences_md": "cons",
        "impact": "medium",
    }
    base.update(overrides)
    return base


async def test_body_size_limit_enforced(client, emails):
    token = await verified_user(client, emails, "bs@example.com")
    org_id = await create_org(client, token, "bs")

    # 25 KB of context → over the 20 KB cap
    big = "x" * 25000
    r = await client.post(
        f"/api/v1/organizations/{org_id}/decisions", headers=auth(token),
        json=_payload(context_md=big),
    )
    assert r.status_code == 400
    assert r.json()["error"]["code"] == "body_too_large"


async def test_body_size_accepts_exact_limit(client, emails):
    token = await verified_user(client, emails, "ex@example.com")
    org_id = await create_org(client, token, "ex")

    # Fill to just under 20480 bytes across the 4 body fields + title
    # title "Size test" = 9 bytes; leave headroom
    chunk = "a" * 5000  # 5000 bytes
    fields = {k: chunk for k in ["context_md", "options_md", "decision_md"]}
    # consequences to fill remaining: 20480 - 9 - 15000 - 4(empty check) → tune
    remaining = 20480 - 9 - 15000 - 5  # ~5466
    fields["consequences_md"] = "b" * remaining
    r = await client.post(
        f"/api/v1/organizations/{org_id}/decisions", headers=auth(token),
        json=_payload(**fields),
    )
    assert r.status_code == 201, r.text


async def test_title_too_long_rejected(client, emails):
    token = await verified_user(client, emails, "tl@example.com")
    org_id = await create_org(client, token, "tl")
    r = await client.post(
        f"/api/v1/organizations/{org_id}/decisions", headers=auth(token),
        json=_payload(title="x" * 501),
    )
    assert r.status_code == 400
    assert r.json()["error"]["code"] == "title_too_long"


async def test_too_many_tags_rejected(client, emails):
    token = await verified_user(client, emails, "tg@example.com")
    org_id = await create_org(client, token, "tg")
    r = await client.post(
        f"/api/v1/organizations/{org_id}/decisions", headers=auth(token),
        json=_payload(tags=[f"t{i}" for i in range(25)]),
    )
    assert r.status_code == 400
    assert r.json()["error"]["code"] == "too_many_tags"


async def test_tags_normalized_and_deduplicated(client, emails):
    token = await verified_user(client, emails, "tn@example.com")
    org_id = await create_org(client, token, "tn")
    r = await client.post(
        f"/api/v1/organizations/{org_id}/decisions", headers=auth(token),
        json=_payload(tags=["  Postgres ", "POSTGRES", "database", "   ", "Database"]),
    )
    assert r.status_code == 201
    assert set(r.json()["tags"]) == {"postgres", "database"}