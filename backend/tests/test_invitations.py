import re

import pytest


async def _verified_user(client, emails, email):
    await client.post("/api/v1/auth/register", json={
        "email": email, "full_name": email.split("@")[0], "password": "P@ssw0rd!",
    })
    otp = re.search(r"\b(\d{6})\b", emails.sent[-1]["body_text"]).group(1)
    await client.post("/api/v1/auth/verify-email", json={"email": email, "otp": otp})
    r = await client.post("/api/v1/auth/login", json={"email": email, "password": "P@ssw0rd!"})
    return r.json()["access_token"]


async def _create_org(client, token, name="IOrg", slug="iorg"):
    r = await client.post("/api/v1/organizations",
                          headers={"authorization": f"Bearer {token}"},
                          json={"name": name, "slug": slug})
    return r.json()["id"]


async def test_invite_and_accept_member(client, emails):
    owner_token = await _verified_user(client, emails, "owner1@example.com")
    org_id = await _create_org(client, owner_token, "Org1", "org1")

    r = await client.post(
        f"/api/v1/organizations/{org_id}/invitations",
        headers={"authorization": f"Bearer {owner_token}"},
        json={"email": "invitee@example.com", "role": "member", "max_uses": 1, "expires_in_hours": 24},
    )
    assert r.status_code == 201
    # Extract invite token from email
    token = re.search(r"token: ([A-Za-z0-9_-]{20,})", emails.sent[-1]["body_text"]).group(1)

    # Invitee registers and accepts
    invitee_token = await _verified_user(client, emails, "invitee@example.com")
    r = await client.post("/api/v1/invitations/accept",
                          headers={"authorization": f"Bearer {invitee_token}"},
                          json={"token": token})
    assert r.status_code == 200
    assert r.json()["role"] == "member"

    # Now invitee can see the org
    r = await client.get("/api/v1/organizations",
                         headers={"authorization": f"Bearer {invitee_token}"})
    assert len(r.json()["organizations"]) == 1


async def test_invite_email_mismatch(client, emails):
    owner_token = await _verified_user(client, emails, "om@example.com")
    org_id = await _create_org(client, owner_token, "MOrg", "morg")
    r = await client.post(
        f"/api/v1/organizations/{org_id}/invitations",
        headers={"authorization": f"Bearer {owner_token}"},
        json={"email": "target@example.com", "role": "member"},
    )
    token = re.search(r"token: ([A-Za-z0-9_-]{20,})", emails.sent[-1]["body_text"]).group(1)
    wrong_token = await _verified_user(client, emails, "wrong@example.com")
    r = await client.post("/api/v1/invitations/accept",
                          headers={"authorization": f"Bearer {wrong_token}"},
                          json={"token": token})
    assert r.status_code == 403
    assert r.json()["error"]["code"] == "email_mismatch"


async def test_invite_single_use(client, emails):
    owner_token = await _verified_user(client, emails, "osu@example.com")
    org_id = await _create_org(client, owner_token, "SUOrg", "suorg")
    r = await client.post(
        f"/api/v1/organizations/{org_id}/invitations",
        headers={"authorization": f"Bearer {owner_token}"},
        json={"email": "su@example.com", "role": "member", "max_uses": 1},
    )
    token = re.search(r"token: ([A-Za-z0-9_-]{20,})", emails.sent[-1]["body_text"]).group(1)
    u1 = await _verified_user(client, emails, "su@example.com")
    r = await client.post("/api/v1/invitations/accept",
                          headers={"authorization": f"Bearer {u1}"},
                          json={"token": token})
    assert r.status_code == 200
    r = await client.post("/api/v1/invitations/accept",
                          headers={"authorization": f"Bearer {u1}"},
                          json={"token": token})
    assert r.status_code == 400


async def test_reviewer_cannot_invite_reviewer(client, emails):
    owner_token = await _verified_user(client, emails, "or@example.com")
    org_id = await _create_org(client, owner_token, "RROrg", "rro")
    # Invite reviewer
    r = await client.post(f"/api/v1/organizations/{org_id}/invitations",
                          headers={"authorization": f"Bearer {owner_token}"},
                          json={"email": "rev@example.com", "role": "reviewer"})
    tok = re.search(r"token: ([A-Za-z0-9_-]{20,})", emails.sent[-1]["body_text"]).group(1)
    reviewer_token = await _verified_user(client, emails, "rev@example.com")
    await client.post("/api/v1/invitations/accept",
                      headers={"authorization": f"Bearer {reviewer_token}"},
                      json={"token": tok})

    # Reviewer tries to invite another reviewer
    r = await client.post(f"/api/v1/organizations/{org_id}/invitations",
                          headers={"authorization": f"Bearer {reviewer_token}"},
                          json={"email": "rev2@example.com", "role": "reviewer"})
    assert r.status_code == 403

    # Enable policy and reviewer tries again - should still fail for reviewer role
    r = await client.patch(f"/api/v1/organizations/{org_id}/settings",
                           headers={"authorization": f"Bearer {owner_token}"},
                           json={"allow_reviewer_invites": True})
    assert r.status_code == 200
    r = await client.post(f"/api/v1/organizations/{org_id}/invitations",
                          headers={"authorization": f"Bearer {reviewer_token}"},
                          json={"email": "rev2@example.com", "role": "reviewer"})
    assert r.status_code == 403  # reviewer->reviewer still disallowed
    # But reviewer->member now allowed
    r = await client.post(f"/api/v1/organizations/{org_id}/invitations",
                          headers={"authorization": f"Bearer {reviewer_token}"},
                          json={"email": "mem3@example.com", "role": "member"})
    assert r.status_code == 201


async def test_revoke_invitation(client, emails):
    owner = await _verified_user(client, emails, "orv@example.com")
    org_id = await _create_org(client, owner, "RVOrg", "rvo")
    r = await client.post(f"/api/v1/organizations/{org_id}/invitations",
                          headers={"authorization": f"Bearer {owner}"},
                          json={"email": "rv@example.com", "role": "member"})
    inv_id = r.json()["id"]
    token = re.search(r"token: ([A-Za-z0-9_-]{20,})", emails.sent[-1]["body_text"]).group(1)

    r = await client.delete(f"/api/v1/organizations/{org_id}/invitations/{inv_id}",
                            headers={"authorization": f"Bearer {owner}"})
    assert r.status_code == 200

    u = await _verified_user(client, emails, "rv@example.com")
    r = await client.post("/api/v1/invitations/accept",
                          headers={"authorization": f"Bearer {u}"},
                          json={"token": token})
    assert r.status_code == 400
    assert r.json()["error"]["code"] == "invite_revoked"