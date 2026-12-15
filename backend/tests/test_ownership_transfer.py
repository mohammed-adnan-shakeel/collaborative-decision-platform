import re


async def _verified(client, emails, email):
    await client.post("/api/v1/auth/register", json={
        "email": email, "full_name": email.split("@")[0], "password": "P@ssw0rd!",
    })
    otp = re.search(r"\b(\d{6})\b", emails.sent[-1]["body_text"]).group(1)
    await client.post("/api/v1/auth/verify-email", json={"email": email, "otp": otp})
    r = await client.post("/api/v1/auth/login", json={"email": email, "password": "P@ssw0rd!"})
    return r.json()["access_token"]


async def _org_with_reviewer(client, emails, slug="oto"):
    owner = await _verified(client, emails, f"{slug}-o@example.com")
    org_id = (await client.post("/api/v1/organizations",
                                headers={"authorization": f"Bearer {owner}"},
                                json={"name": slug, "slug": slug})).json()["id"]
    await client.post(f"/api/v1/organizations/{org_id}/invitations",
                      headers={"authorization": f"Bearer {owner}"},
                      json={"email": f"{slug}-r@example.com", "role": "reviewer"})
    tok = re.search(r"token: ([A-Za-z0-9_-]{20,})", emails.sent[-1]["body_text"]).group(1)
    rev = await _verified(client, emails, f"{slug}-r@example.com")
    await client.post("/api/v1/invitations/accept",
                      headers={"authorization": f"Bearer {rev}"},
                      json={"token": tok})
    # Get reviewer's user_id
    r = await client.get(f"/api/v1/organizations/{org_id}/members",
                         headers={"authorization": f"Bearer {owner}"})
    rev_id = next(m["user_id"] for m in r.json()["members"] if m["role"] == "reviewer")
    return org_id, owner, rev, rev_id


async def test_transfer_happy_path(client, emails):
    org_id, owner, rev, rev_id = await _org_with_reviewer(client, emails, "tp1")
    r = await client.post(f"/api/v1/organizations/{org_id}/ownership-transfer",
                          headers={"authorization": f"Bearer {owner}"},
                          json={"to_user_id": rev_id, "new_role_for_me": "member"})
    assert r.status_code == 200

    r = await client.post(f"/api/v1/organizations/{org_id}/ownership-transfer/accept",
                          headers={"authorization": f"Bearer {rev}"})
    assert r.status_code == 200

    # Verify roles
    r = await client.get("/api/v1/organizations",
                         headers={"authorization": f"Bearer {rev}"})
    assert next(o for o in r.json()["organizations"] if o["id"] == org_id)["my_role"] == "owner"
    r = await client.get("/api/v1/organizations",
                         headers={"authorization": f"Bearer {owner}"})
    assert next(o for o in r.json()["organizations"] if o["id"] == org_id)["my_role"] == "member"


async def test_transfer_decline(client, emails):
    org_id, owner, rev, rev_id = await _org_with_reviewer(client, emails, "tp2")
    await client.post(f"/api/v1/organizations/{org_id}/ownership-transfer",
                      headers={"authorization": f"Bearer {owner}"},
                      json={"to_user_id": rev_id, "new_role_for_me": "reviewer"})
    r = await client.post(f"/api/v1/organizations/{org_id}/ownership-transfer/decline",
                          headers={"authorization": f"Bearer {rev}"})
    assert r.status_code == 200

    # Owner still owner
    r = await client.get("/api/v1/organizations",
                         headers={"authorization": f"Bearer {owner}"})
    assert next(o for o in r.json()["organizations"] if o["id"] == org_id)["my_role"] == "owner"


async def test_transfer_self_rejected(client, emails):
    owner = await _verified(client, emails, "self@example.com")
    org_id = (await client.post("/api/v1/organizations",
                                headers={"authorization": f"Bearer {owner}"},
                                json={"name": "S", "slug": "selfo"})).json()["id"]
    r = await client.get("/api/v1/auth/me", headers={"authorization": f"Bearer {owner}"})
    my_id = r.json()["id"]
    r = await client.post(f"/api/v1/organizations/{org_id}/ownership-transfer",
                          headers={"authorization": f"Bearer {owner}"},
                          json={"to_user_id": my_id, "new_role_for_me": "reviewer"})
    assert r.status_code == 400
    assert r.json()["error"]["code"] == "self_transfer"