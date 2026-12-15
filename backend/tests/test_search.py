from tests._helpers import auth, create_org, invite_and_accept, verified_user


def _payload(**kw) -> dict:
    base = {
        "title": "T", "context_md": "c", "options_md": "o",
        "decision_md": "d", "consequences_md": "x", "impact": "medium",
    }
    base.update(kw)
    return base


async def _create(client, token, org_id, **kw) -> str:
    r = await client.post(
        f"/api/v1/organizations/{org_id}/decisions", headers=auth(token), json=_payload(**kw)
    )
    assert r.status_code == 201, r.text
    return r.json()["id"]


async def test_search_basic_fulltext(client, emails):
    token = await verified_user(client, emails, "sb1@example.com")
    org_id = await create_org(client, token, "sb1")
    await _create(client, token, org_id,
                  title="Adopt PostgreSQL",
                  decision_md="We will use PostgreSQL 16 as the primary database.")
    await _create(client, token, org_id,
                  title="Adopt Redis",
                  decision_md="We will use Redis for caching.")

    r = await client.get(
        f"/api/v1/organizations/{org_id}/search?q=postgresql", headers=auth(token)
    )
    assert r.status_code == 200
    assert r.json()["total"] == 1
    assert r.json()["decisions"][0]["title"] == "Adopt PostgreSQL"


async def test_search_requires_query(client, emails):
    token = await verified_user(client, emails, "sq@example.com")
    org_id = await create_org(client, token, "sq")
    r = await client.get(
        f"/api/v1/organizations/{org_id}/search", headers=auth(token)
    )
    assert r.status_code == 422  # missing required q param


async def test_search_empty_results(client, emails):
    token = await verified_user(client, emails, "se@example.com")
    org_id = await create_org(client, token, "se")
    r = await client.get(
        f"/api/v1/organizations/{org_id}/search?q=xyzzynotfound", headers=auth(token)
    )
    assert r.status_code == 200
    assert r.json()["total"] == 0
    assert r.json()["decisions"] == []


async def test_search_tenant_scoped(client, emails):
    a = await verified_user(client, emails, "sa@example.com")
    b = await verified_user(client, emails, "sb2@example.com")
    org_a = await create_org(client, a, "sa")
    org_b = await create_org(client, b, "sb2")
    await _create(client, a, org_a, title="PostgreSQL decision",
                  decision_md="We chose PostgreSQL.")
    await _create(client, b, org_b, title="PostgreSQL decision",
                  decision_md="We also chose PostgreSQL.")

    # A cannot see B's decision even by matching title
    r = await client.get(
        f"/api/v1/organizations/{org_a}/search?q=postgresql", headers=auth(a)
    )
    assert r.json()["total"] == 1
    r = await client.get(
        f"/api/v1/organizations/{org_b}/search?q=postgresql", headers=auth(b)
    )
    assert r.json()["total"] == 1

    # Cross-tenant attempt
    r = await client.get(
        f"/api/v1/organizations/{org_b}/search?q=postgresql", headers=auth(a)
    )
    assert r.status_code == 404


async def test_search_filters_and_pagination(client, emails):
    token = await verified_user(client, emails, "sf@example.com")
    org_id = await create_org(client, token, "sf")
    await _create(client, token, org_id, title="postgres high",
                  decision_md="postgres", impact="high", tags=["db"])
    await _create(client, token, org_id, title="postgres low",
                  decision_md="postgres", impact="low", tags=["db"])
    await _create(client, token, org_id, title="postgres medium",
                  decision_md="postgres", impact="medium", tags=["cache"])

    # Filter by impact
    r = await client.get(
        f"/api/v1/organizations/{org_id}/search?q=postgres&impact=high",
        headers=auth(token),
    )
    assert r.json()["total"] == 1
    assert r.json()["decisions"][0]["title"] == "postgres high"

    # Filter by tag
    r = await client.get(
        f"/api/v1/organizations/{org_id}/search?q=postgres&tag=cache",
        headers=auth(token),
    )
    assert r.json()["total"] == 1

    # Pagination
    r = await client.get(
        f"/api/v1/organizations/{org_id}/search?q=postgres&limit=2&offset=0",
        headers=auth(token),
    )
    assert r.json()["total"] == 3
    assert len(r.json()["decisions"]) == 2

    r = await client.get(
        f"/api/v1/organizations/{org_id}/search?q=postgres&limit=2&offset=2",
        headers=auth(token),
    )
    assert len(r.json()["decisions"]) == 1


async def test_search_excludes_deleted_drafts(client, emails):
    token = await verified_user(client, emails, "sdd@example.com")
    org_id = await create_org(client, token, "sdd")
    did = await _create(client, token, org_id, title="postgres decision",
                        decision_md="postgres")
    await client.delete(
        f"/api/v1/organizations/{org_id}/decisions/{did}", headers=auth(token)
    )
    r = await client.get(
        f"/api/v1/organizations/{org_id}/search?q=postgres", headers=auth(token)
    )
    assert r.json()["total"] == 0


async def test_search_updates_after_edit(client, emails):
    token = await verified_user(client, emails, "sue@example.com")
    org_id = await create_org(client, token, "sue")
    did = await _create(client, token, org_id, title="unrelated",
                        decision_md="unrelated content")
    # No match initially
    r = await client.get(
        f"/api/v1/organizations/{org_id}/search?q=postgresql", headers=auth(token)
    )
    assert r.json()["total"] == 0
    # Edit to include postgresql
    await client.patch(
        f"/api/v1/organizations/{org_id}/decisions/{did}",
        headers=auth(token),
        json={"expected_version": 0, "decision_md": "We use PostgreSQL 16"},
    )
    r = await client.get(
        f"/api/v1/organizations/{org_id}/search?q=postgresql", headers=auth(token)
    )
    assert r.json()["total"] == 1


async def test_search_sort_options(client, emails):
    token = await verified_user(client, emails, "sso@example.com")
    org_id = await create_org(client, token, "sso")
    await _create(client, token, org_id, title="Alpha zebra", decision_md="zebra")
    await _create(client, token, org_id, title="Beta zebra", decision_md="zebra")
    r = await client.get(
        f"/api/v1/organizations/{org_id}/search?q=zebra&sort=title_asc",
        headers=auth(token),
    )
    assert [d["title"] for d in r.json()["decisions"]] == ["Alpha zebra", "Beta zebra"]
    r = await client.get(
        f"/api/v1/organizations/{org_id}/search?q=zebra&sort=title_desc",
        headers=auth(token),
    )
    assert [d["title"] for d in r.json()["decisions"]] == ["Beta zebra", "Alpha zebra"]