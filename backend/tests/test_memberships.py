import re


async def _verified(client, emails, email):
    await client.post("/api/v1/auth/register", json={
        "email": email, "full_name": email.split("@")[0], "password": "P@ssw0rd!",
    })
    otp = re.search(r"\b(\d{6})\b", emails.sent[-1]["body_text"]).group(1)
    await client.post("/api/v1/auth/verify-email", json={"email": email, "otp": otp})
    r = await client.post("/api/v1/auth/login", json={"email": email, "password": "P@ssw0rd!"})
    return r.json()["access_token"]


async def _org_with_members(client, emails, org_name="MOrg", slug="morg"):
    owner = await _verified(client, emails, f"{slug}-owner@example.com")
    r = await client.post("/api/v1/organizations",
                          headers={"authorization": f"Bearer {owner}"},
                          json={"name": org_name, "slug": slug})
    org_id = r.json()["id"]
    r = await client.post(f"/api/v1/organizations/{org_id}/invitations",
                          headers={"authorization": f"Bearer {owner}"},
                          json={"email": f"{slug}-rev@example.com", "role": "reviewer"})
    tok = re.search(r"token: ([A-Za-z0-9_-]{20,})", emails.sent[-1]["body_text"]).group(1)
    rev = await _verified(client, emails, f"{slug}-rev@example.com")
    await client.post("/api/v1/invitations/accept",
                      headers={"authorization": f"Bearer {rev}"},
                      json={"token": tok})
    return org_id, owner, rev


async def test_change_role_and_remove(client, emails):
    org_id, owner, rev = await _org_with_members(client, emails)
    # Owner changes reviewer to member
    r = await client.get(f"/api/v1/organizations/{org_id}/members",
                         headers={"authorization": f"Bearer {owner}"})
    members = r.json()["members"]
    rev_id = next(m["user_id"] for m in members if m["role"] == "reviewer")
    r = await client.patch(f"/api/v1/organizations/{org_id}/members/{rev_id}",
                           headers={"authorization": f"Bearer {owner}"},
                           json={"role": "member"})
    assert r.status_code == 200

    # Remove
    r = await client.delete(f"/api/v1/organizations/{org_id}/members/{rev_id}",
                            headers={"authorization": f"Bearer {owner}"})
    assert r.status_code == 200

    # Removed member loses access
    r = await client.get("/api/v1/organizations",
                         headers={"authorization": f"Bearer {rev}"})
    assert len(r.json()["organizations"]) == 0


async def test_last_owner_protected(client, emails):
    owner = await _verified(client, emails, "lo@example.com")
    r = await client.post("/api/v1/organizations",
                          headers={"authorization": f"Bearer {owner}"},
                          json={"name": "LO", "slug": "lo-org"})
    org_id = r.json()["id"]
    r = await client.get(f"/api/v1/organizations/{org_id}/members",
                         headers={"authorization": f"Bearer {owner}"})
    owner_id = r.json()["members"][0]["user_id"]

    r = await client.patch(f"/api/v1/organizations/{org_id}/members/{owner_id}",
                           headers={"authorization": f"Bearer {owner}"},
                           json={"role": "member"})
    assert r.status_code == 409
    assert r.json()["error"]["code"] == "last_owner"

    r = await client.delete(f"/api/v1/organizations/{org_id}/members/{owner_id}",
                            headers={"authorization": f"Bearer {owner}"})
    assert r.status_code == 409
    assert r.json()["error"]["code"] == "last_owner"


async def test_only_owner_can_change_roles(client, emails):
    org_id, owner, rev = await _org_with_members(client, emails)
    r = await client.get(f"/api/v1/organizations/{org_id}/members",
                         headers={"authorization": f"Bearer {rev}"})
    rev_id = next(m["user_id"] for m in r.json()["members"] if m["role"] == "reviewer")

    r = await client.patch(f"/api/v1/organizations/{org_id}/members/{rev_id}",
                           headers={"authorization": f"Bearer {rev}"},
                           json={"role": "owner"})
    assert r.status_code == 403