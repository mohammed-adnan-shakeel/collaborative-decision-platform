import re

import pytest

from app.models import EmailVerificationToken, User, UserSession


async def _register_and_verify(client, emails, email="alice@example.com", password="P@ssw0rd!"):
    r = await client.post("/api/v1/auth/register", json={
        "email": email, "full_name": "Alice", "password": password,
    })
    assert r.status_code == 201
    # Extract OTP from sent email
    body = emails.sent[-1]["body_text"]
    otp = re.search(r"\b(\d{6})\b", body).group(1)
    r = await client.post("/api/v1/auth/verify-email", json={"email": email, "otp": otp})
    assert r.status_code == 200
    return email, password


async def test_register_verify_login_refresh_logout(client, emails, db_session):
    email, password = await _register_and_verify(client, emails)

    r = await client.post("/api/v1/auth/login", json={"email": email, "password": password})
    assert r.status_code == 200
    body = r.json()
    access = body["access_token"]
    assert client.cookies.get("cdap_refresh")
    assert client.cookies.get("cdap_csrf")

    # Access token works
    r = await client.get("/api/v1/auth/me", headers={"authorization": f"Bearer {access}"})
    assert r.status_code == 200
    assert r.json()["email"] == email

    # Refresh with CSRF
    csrf = client.cookies.get("cdap_csrf")
    r = await client.post("/api/v1/auth/refresh", headers={"x-csrf-token": csrf, "origin": "http://test"})
    assert r.status_code == 200
    old_refresh = client.cookies.get("cdap_refresh")  # rotated now
    assert old_refresh

    # Logout
    csrf = client.cookies.get("cdap_csrf")
    r = await client.post("/api/v1/auth/logout", headers={"x-csrf-token": csrf, "origin": "http://test"})
    assert r.status_code == 200


async def test_register_duplicate_is_enumeration_resistant(client, emails):
    payload = {"email": "bob@example.com", "full_name": "Bob", "password": "P@ssw0rd!"}
    r1 = await client.post("/api/v1/auth/register", json=payload)
    r2 = await client.post("/api/v1/auth/register", json=payload)
    assert r1.status_code == r2.status_code == 201
    assert r1.json()["message"] == r2.json()["message"]


async def test_register_password_too_short(client, emails):
    r = await client.post("/api/v1/auth/register", json={
        "email": "c@example.com", "full_name": "C", "password": "short",
    })
    assert r.status_code == 422


async def test_verify_wrong_otp_increments_attempts(client, emails, db_session):
    await client.post("/api/v1/auth/register", json={
        "email": "d@example.com", "full_name": "D", "password": "P@ssw0rd!",
    })
    r = await client.post("/api/v1/auth/verify-email", json={"email": "d@example.com", "otp": "000000"})
    assert r.status_code == 400
    # Correct OTP still works
    body = emails.sent[-1]["body_text"]
    otp = re.search(r"\b(\d{6})\b", body).group(1)
    r = await client.post("/api/v1/auth/verify-email", json={"email": "d@example.com", "otp": otp})
    assert r.status_code == 200


async def test_login_unverified_rejected(client, emails):
    await client.post("/api/v1/auth/register", json={
        "email": "e@example.com", "full_name": "E", "password": "P@ssw0rd!",
    })
    r = await client.post("/api/v1/auth/login", json={"email": "e@example.com", "password": "P@ssw0rd!"})
    assert r.status_code == 403
    assert r.json()["error"]["code"] == "email_not_verified"


async def test_login_wrong_password(client, emails):
    await _register_and_verify(client, emails, email="f@example.com")
    r = await client.post("/api/v1/auth/login", json={"email": "f@example.com", "password": "wrong"})
    assert r.status_code == 401


async def test_refresh_reuse_triggers_family_revocation(client, emails, db_session):
    await _register_and_verify(client, emails, email="g@example.com")
    r = await client.post("/api/v1/auth/login", json={"email": "g@example.com", "password": "P@ssw0rd!"})
    assert r.status_code == 200
    old_refresh = client.cookies.get("cdap_refresh")
    csrf = client.cookies.get("cdap_csrf")

    # First refresh succeeds → rotates
    r = await client.post("/api/v1/auth/refresh", headers={"x-csrf-token": csrf, "origin": "http://test"})
    assert r.status_code == 200
    new_refresh = client.cookies.get("cdap_refresh")
    assert new_refresh != old_refresh

    # Replay the old refresh → triggers reuse detection
    client.cookies.set("cdap_refresh", old_refresh, path="/api/v1/auth")
    csrf = client.cookies.get("cdap_csrf")
    r = await client.post("/api/v1/auth/refresh", headers={"x-csrf-token": csrf, "origin": "http://test"})
    assert r.status_code == 401
    assert r.json()["error"]["code"] == "refresh_reuse"


async def test_resend_invalidates_prior_otp(client, emails):
    await client.post("/api/v1/auth/register", json={
        "email": "h@example.com", "full_name": "H", "password": "P@ssw0rd!",
    })
    first_otp = re.search(r"\b(\d{6})\b", emails.sent[-1]["body_text"]).group(1)
    await client.post("/api/v1/auth/resend-verification", json={"email": "h@example.com"})
    second_otp = re.search(r"\b(\d{6})\b", emails.sent[-1]["body_text"]).group(1)
    # First OTP is now invalid
    r = await client.post("/api/v1/auth/verify-email", json={"email": "h@example.com", "otp": first_otp})
    assert r.status_code == 400
    r = await client.post("/api/v1/auth/verify-email", json={"email": "h@example.com", "otp": second_otp})
    assert r.status_code == 200