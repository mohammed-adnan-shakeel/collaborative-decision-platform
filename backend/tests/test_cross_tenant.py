import re

import pytest


async def _verified(client, emails, email):
    await client.post("/api/v1/auth/register", json={
        "email": email, "full_name": email.split("@")[0], "password": "P@ssw0rd!",
    })
    otp = re.search(r"\b(\d{6})\b", emails.sent[-1]["body_text"]).group(1)
    await client.post("/api/v1/auth/verify-email", json={"email": email, "otp": otp})
    r = await client.post("/api/v1/auth/login", json={"email": email, "password": "P@ssw0rd!"})
    return r.json()["access_token"]


async def test_cross_tenant_access_denied(client, emails):
    a = await _verified(client, emails, "ct-a@example.com")
    b = await _verified(client, emails, "ct-b@example.com")
    org_a = (await client.post("/api/v1/organizations",
                               headers={"authorization": f"Bearer {a}"},
                               json={"name": "A", "slug": "cta"})).json()["id"]
    org_b = (await client.post("/api/v1/organizations",
                               headers={"authorization": f"Bearer {b}"},
                               json={"name": "B", "slug": "ctb"})).json()["id"]

    # User A tries to access org B endpoints
    for path in [
        f"/api/v1/organizations/{org_b}",
        f"/api/v1/organizations/{org_b}/members",
        f"/api/v1/organizations/{org_b}/settings",
        f"/api/v1/organizations/{org_b}/domains",
        f"/api/v1/organizations/{org_b}/invitations",
    ]:
        r = await client.get(path, headers={"authorization": f"Bearer {a}"})
        # Either 404 (hidden) or 403
        assert r.status_code in (403, 404), f"{path} returned {r.status_code}"

    # Nonexistent org also returns 404
    r = await client.get("/api/v1/organizations/00000000-0000-0000-0000-000000000000",
                         headers={"authorization": f"Bearer {a}"})
    assert r.status_code == 404


async def test_cannot_modify_other_org(client, emails):
    a = await _verified(client, emails, "cm-a@example.com")
    b = await _verified(client, emails, "cm-b@example.com")
    org_a = (await client.post("/api/v1/organizations",
                               headers={"authorization": f"Bearer {a}"},
                               json={"name": "A", "slug": "cma"})).json()["id"]
    org_b = (await client.post("/api/v1/organizations",
                               headers={"authorization": f"Bearer {b}"},
                               json={"name": "B", "slug": "cmb"})).json()["id"]

    r = await client.patch(f"/api/v1/organizations/{org_b}",
                           headers={"authorization": f"Bearer {a}"},
                           json={"name": "Hijacked"})
    assert r.status_code in (403, 404)

    r = await client.post(f"/api/v1/organizations/{org_b}/suspend",
                          headers={"authorization": f"Bearer {a}"})
    assert r.status_code in (403, 404)

    r = await client.delete(f"/api/v1/organizations/{org_b}",
                            headers={"authorization": f"Bearer {a}"})
    assert r.status_code in (403, 404)