import re
from uuid import UUID

from httpx import AsyncClient


async def verified_user(client: AsyncClient, emails, email: str, password: str = "P@ssw0rd!") -> str:
    await client.post("/api/v1/auth/register", json={
        "email": email, "full_name": email.split("@")[0], "password": password,
    })
    otp = re.search(r"\b(\d{6})\b", emails.sent[-1]["body_text"]).group(1)
    await client.post("/api/v1/auth/verify-email", json={"email": email, "otp": otp})
    r = await client.post("/api/v1/auth/login", json={"email": email, "password": password})
    return r.json()["access_token"]


async def create_org(client: AsyncClient, token: str, slug: str, name: str | None = None) -> str:
    safe_slug = f"{slug}-org" if len(slug) < 3 else slug
    r = await client.post(
        "/api/v1/organizations",
        headers={"authorization": f"Bearer {token}"},
        json={"name": name or slug, "slug": safe_slug},
    )
    assert r.status_code == 201, r.text
    return r.json()["id"]


def auth(token: str) -> dict:
    return {"authorization": f"Bearer {token}"}


async def invite_and_accept(
    client: AsyncClient, emails, owner_token: str, org_id: str, email: str, role: str,
) -> str:
    r = await client.post(
        f"/api/v1/organizations/{org_id}/invitations",
        headers=auth(owner_token),
        json={"email": email, "role": role},
    )
    assert r.status_code == 201, r.text
    token = re.search(r"token: ([A-Za-z0-9_-]{20,})", emails.sent[-1]["body_text"]).group(1)
    invitee_token = await verified_user(client, emails, email)
    r = await client.post(
        "/api/v1/invitations/accept", headers=auth(invitee_token), json={"token": token},
    )
    assert r.status_code == 200, r.text
    return invitee_token