import re

import pytest

from app.services import domains as dom_svc


async def _verified(client, emails, email):
    await client.post("/api/v1/auth/register", json={
        "email": email, "full_name": email.split("@")[0], "password": "P@ssw0rd!",
    })
    otp = re.search(r"\b(\d{6})\b", emails.sent[-1]["body_text"]).group(1)
    await client.post("/api/v1/auth/verify-email", json={"email": email, "otp": otp})
    r = await client.post("/api/v1/auth/login", json={"email": email, "password": "P@ssw0rd!"})
    return r.json()["access_token"]


async def test_verify_domain_flow(client, emails, monkeypatch):
    owner = await _verified(client, emails, "d@example.com")
    r = await client.post("/api/v1/organizations",
                          headers={"authorization": f"Bearer {owner}"},
                          json={"name": "DomOrg", "slug": "domorg"})
    org_id = r.json()["id"]

    r = await client.post(f"/api/v1/organizations/{org_id}/domains",
                          headers={"authorization": f"Bearer {owner}"},
                          json={"domain": "acme.example"})
    assert r.status_code == 201
    challenge = r.json()
    record_value = challenge["record_value"]

    monkeypatch.setattr(dom_svc, "_lookup_txt", lambda d: [record_value])

    r = await client.post(
        f"/api/v1/organizations/{org_id}/domains/{challenge['id']}/verify",
        headers={"authorization": f"Bearer {owner}"},
    )
    assert r.status_code == 200
    assert r.json()["status"] == "verified"

    # Org now verified
    r = await client.get(f"/api/v1/organizations/{org_id}",
                         headers={"authorization": f"Bearer {owner}"})
    assert r.json()["is_verified_org"] is True
    assert r.json()["verified_domain"] == "acme.example"


async def test_consumer_domain_rejected(client, emails):
    owner = await _verified(client, emails, "cd@example.com")
    r = await client.post("/api/v1/organizations",
                          headers={"authorization": f"Bearer {owner}"},
                          json={"name": "CD", "slug": "cdo"})
    org_id = r.json()["id"]
    r = await client.post(f"/api/v1/organizations/{org_id}/domains",
                          headers={"authorization": f"Bearer {owner}"},
                          json={"domain": "gmail.com"})
    assert r.status_code == 400
    assert r.json()["error"]["code"] == "consumer_domain"


async def test_verification_fails_without_txt(client, emails, monkeypatch):
    owner = await _verified(client, emails, "nf@example.com")
    r = await client.post("/api/v1/organizations",
                          headers={"authorization": f"Bearer {owner}"},
                          json={"name": "NF", "slug": "nfo"})
    org_id = r.json()["id"]
    r = await client.post(f"/api/v1/organizations/{org_id}/domains",
                          headers={"authorization": f"Bearer {owner}"},
                          json={"domain": "missing.example"})
    challenge = r.json()
    monkeypatch.setattr(dom_svc, "_lookup_txt", lambda d: [])
    r = await client.post(
        f"/api/v1/organizations/{org_id}/domains/{challenge['id']}/verify",
        headers={"authorization": f"Bearer {owner}"},
    )
    assert r.status_code == 400
    assert r.json()["error"]["code"] == "verification_failed"


async def test_domain_conflict_across_orgs(client, emails, monkeypatch):
    a = await _verified(client, emails, "conf-a@example.com")
    b = await _verified(client, emails, "conf-b@example.com")
    org_a = (await client.post("/api/v1/organizations",
                               headers={"authorization": f"Bearer {a}"},
                               json={"name": "A", "slug": "confa"})).json()["id"]
    org_b = (await client.post("/api/v1/organizations",
                               headers={"authorization": f"Bearer {b}"},
                               json={"name": "B", "slug": "confb"})).json()["id"]

    ca = (await client.post(f"/api/v1/organizations/{org_a}/domains",
                            headers={"authorization": f"Bearer {a}"},
                            json={"domain": "shared.example"})).json()
    monkeypatch.setattr(dom_svc, "_lookup_txt", lambda d: [ca["record_value"]])
    await client.post(f"/api/v1/organizations/{org_a}/domains/{ca['id']}/verify",
                      headers={"authorization": f"Bearer {a}"})

    # Org B cannot create a challenge for the same verified domain
    r = await client.post(f"/api/v1/organizations/{org_b}/domains",
                          headers={"authorization": f"Bearer {b}"},
                          json={"domain": "shared.example"})
    assert r.status_code == 409
    assert r.json()["error"]["code"] == "domain_taken"