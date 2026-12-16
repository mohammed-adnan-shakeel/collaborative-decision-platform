import re

from app.models import UserSession


async def _register_and_verify(client, emails, email="r@example.com"):
    await client.post("/api/v1/auth/register", json={
        "email": email, "full_name": "R", "password": "P@ssw0rd!",
    })
    otp = re.search(r"(?<![A-Za-z0-9_-])(\d{6})(?![A-Za-z0-9_-])", emails.sent[-1]["body_text"]).group(1)
    await client.post("/api/v1/auth/verify-email", json={"email": email, "otp": otp})
    return email


async def test_password_reset_flow(client, emails):
    email = await _register_and_verify(client, emails)
    # Login to create a session
    r = await client.post("/api/v1/auth/login", json={"email": email, "password": "P@ssw0rd!"})
    assert r.status_code == 200
    access_before = r.json()["access_token"]

    # Request reset
    r = await client.post("/api/v1/auth/password/forgot", json={"email": email})
    assert r.status_code == 200
    token = re.search(r"(?<![A-Za-z0-9_-])([A-Za-z0-9_-]{20,})(?![A-Za-z0-9_-])", emails.sent[-1]["body_text"]).group(1)

    # Reset
    r = await client.post("/api/v1/auth/password/reset", json={
        "token": token, "new_password": "NewP@ssw0rd!",
    })
    assert r.status_code == 200

    # Old access token now invalid (session revoked)
    r = await client.get("/api/v1/auth/me", headers={"authorization": f"Bearer {access_before}"})
    assert r.status_code == 401

    # New password works
    r = await client.post("/api/v1/auth/login", json={"email": email, "password": "NewP@ssw0rd!"})
    assert r.status_code == 200


async def test_password_reset_token_single_use(client, emails):
    email = await _register_and_verify(client, emails, email="s@example.com")
    await client.post("/api/v1/auth/password/forgot", json={"email": email})
    token = re.search(r"(?<![A-Za-z0-9_-])([A-Za-z0-9_-]{20,})(?![A-Za-z0-9_-])", emails.sent[-1]["body_text"]).group(1)
    r1 = await client.post("/api/v1/auth/password/reset", json={"token": token, "new_password": "New1P@ss!"})
    assert r1.status_code == 200
    r2 = await client.post("/api/v1/auth/password/reset", json={"token": token, "new_password": "New2P@ss!"})
    assert r2.status_code == 400


async def test_password_reuse_rejected(client, emails):
    email = await _register_and_verify(client, emails, email="t@example.com")
    await client.post("/api/v1/auth/password/forgot", json={"email": email})
    token = re.search(r"(?<![A-Za-z0-9_-])([A-Za-z0-9_-]{20,})(?![A-Za-z0-9_-])", emails.sent[-1]["body_text"]).group(1)
    r = await client.post("/api/v1/auth/password/reset", json={"token": token, "new_password": "P@ssw0rd!"})
    assert r.status_code == 400
    assert r.json()["error"]["code"] == "password_reuse"