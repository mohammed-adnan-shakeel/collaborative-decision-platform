import asyncio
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


async def test_concurrent_org_creation_quota(client, emails):
    token = await _verified(client, emails, "concur@example.com")
    # Fire 4 concurrent creates; only 3 should succeed
    responses = await asyncio.gather(*[
        client.post("/api/v1/organizations",
                    headers={"authorization": f"Bearer {token}"},
                    json={"name": f"C{i}", "slug": f"concur-{i}"})
        for i in range(4)
    ])
    statuses = sorted(r.status_code for r in responses)
    assert statuses == [201, 201, 201, 409]