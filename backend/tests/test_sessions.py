import re


async def _login(client, emails, email="sess@example.com"):
    await client.post("/api/v1/auth/register", json={
        "email": email, "full_name": "S", "password": "P@ssw0rd!",
    })
    otp = re.search(r"\b(\d{6})\b", emails.sent[-1]["body_text"]).group(1)
    await client.post("/api/v1/auth/verify-email", json={"email": email, "otp": otp})
    r = await client.post("/api/v1/auth/login", json={"email": email, "password": "P@ssw0rd!"})
    return r.json()["access_token"]


async def test_list_and_revoke_sessions(client, emails):
    access = await _login(client, emails)
    r = await client.get("/api/v1/auth/me/sessions", headers={"authorization": f"Bearer {access}"})
    assert r.status_code == 200
    sessions = r.json()["sessions"]
    assert len(sessions) == 1
    assert sessions[0]["is_current"] is True
    sid = sessions[0]["id"]

    r = await client.delete(f"/api/v1/auth/me/sessions/{sid}", headers={"authorization": f"Bearer {access}"})
    assert r.status_code == 200

    # Access token now invalid
    r = await client.get("/api/v1/auth/me", headers={"authorization": f"Bearer {access}"})
    assert r.status_code == 401


async def test_last_auth_method_protected(client, emails):
    access = await _login(client, emails, email="last@example.com")
    r = await client.delete("/api/v1/auth/me/auth-methods/password",
                             headers={"authorization": f"Bearer {access}"})
    assert r.status_code == 400
    assert r.json()["error"]["code"] == "last_auth_method"