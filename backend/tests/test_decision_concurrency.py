import asyncio

from tests._helpers import auth, create_org, verified_user


def _payload(**overrides) -> dict:
    base = {
        "title": "Concurrent",
        "context_md": "ctx", "options_md": "opt",
        "decision_md": "dec", "consequences_md": "cons",
        "impact": "medium",
    }
    base.update(overrides)
    return base


async def test_concurrent_sequence_allocation(client, emails):
    token = await verified_user(client, emails, "sq@example.com")
    org_id = await create_org(client, token, "sq")
    responses = await asyncio.gather(*[
        client.post(
            f"/api/v1/organizations/{org_id}/decisions", headers=auth(token),
            json=_payload(title=f"T{i}"),
        )
        for i in range(6)
    ])
    assert all(r.status_code == 201 for r in responses), [r.status_code for r in responses]
    sequences = sorted(r.json()["sequence_num"] for r in responses)
    assert sequences == [1, 2, 3, 4, 5, 6]


async def test_concurrent_patch_only_one_wins(client, emails):
    token = await verified_user(client, emails, "cp@example.com")
    org_id = await create_org(client, token, "cp")
    did = (await client.post(
        f"/api/v1/organizations/{org_id}/decisions", headers=auth(token), json=_payload()
    )).json()["id"]

    results = await asyncio.gather(*[
        client.patch(
            f"/api/v1/organizations/{org_id}/decisions/{did}", headers=auth(token),
            json={"expected_version": 0, "title": f"Winner-{i}"},
        )
        for i in range(3)
    ])
    statuses = sorted(r.status_code for r in results)
    # Exactly one wins; the rest get 409
    assert statuses.count(200) == 1, statuses
    assert statuses.count(409) == 2, statuses


async def test_decision_quota_enforced(client, emails, monkeypatch):
    # Lower the quota via settings for this test
    from app.core.config import get_settings
    s = get_settings()
    monkeypatch.setattr(s, "decision_quota_per_org", 2)

    token = await verified_user(client, emails, "dq@example.com")
    org_id = await create_org(client, token, "dq")
    for i in range(2):
        r = await client.post(
            f"/api/v1/organizations/{org_id}/decisions", headers=auth(token),
            json=_payload(title=f"Q{i}"),
        )
        assert r.status_code == 201
    r = await client.post(
        f"/api/v1/organizations/{org_id}/decisions", headers=auth(token),
        json=_payload(title="Over quota"),
    )
    assert r.status_code == 409
    assert r.json()["error"]["code"] == "quota_exceeded"