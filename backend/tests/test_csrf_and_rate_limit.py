import re


async def test_refresh_without_csrf_rejected(client, emails):
    await client.post("/api/v1/auth/register", json={
        "email": "csrf@example.com", "full_name": "C", "password": "P@ssw0rd!",
    })
    otp = re.search(r"\b(\d{6})\b", emails.sent[-1]["body_text"]).group(1)
    await client.post("/api/v1/auth/verify-email", json={"email": "csrf@example.com", "otp": otp})
    r = await client.post("/api/v1/auth/login", json={"email": "csrf@example.com", "password": "P@ssw0rd!"})
    assert r.status_code == 200
    # No csrf header, no origin
    r = await client.post("/api/v1/auth/refresh")
    assert r.status_code == 403


async def test_refresh_with_mismatched_csrf_rejected(client, emails):
    await client.post("/api/v1/auth/register", json={
        "email": "csrf2@example.com", "full_name": "C", "password": "P@ssw0rd!",
    })
    otp = re.search(r"\b(\d{6})\b", emails.sent[-1]["body_text"]).group(1)
    await client.post("/api/v1/auth/verify-email", json={"email": "csrf2@example.com", "otp": otp})
    r = await client.post("/api/v1/auth/login", json={"email": "csrf2@example.com", "password": "P@ssw0rd!"})
    assert r.status_code == 200
    r = await client.post("/api/v1/auth/refresh",
                          headers={"x-csrf-token": "wrong", "origin": "http://test"})
    assert r.status_code == 403


async def test_register_rate_limited(client, emails):
    for i in range(5):
        await client.post("/api/v1/auth/register", json={
            "email": f"rl{i}@example.com", "full_name": "X", "password": "P@ssw0rd!",
        })
    r = await client.post("/api/v1/auth/register", json={
        "email": "rl6@example.com", "full_name": "X", "password": "P@ssw0rd!",
    })
    assert r.status_code == 429