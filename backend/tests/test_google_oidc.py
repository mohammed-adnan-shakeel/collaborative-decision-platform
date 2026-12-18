from app.services import google_oidc


async def test_google_start_redirects_and_sets_state(client):
    r = await client.get("/api/v1/auth/google/start", follow_redirects=False)
    assert r.status_code == 302
    assert "accounts.google.com" in r.headers["location"]
    assert client.cookies.get("cdap_oauth_state")


async def test_google_callback_creates_user(client, emails, monkeypatch, db_session):
    async def fake_exchange(code, verifier):
        return {"id_token": "fake-jwt"}

    async def fake_validate(id_token, access_token=None):
        return {"sub": "google-sub-1", "email": "newg@example.com", "email_verified": True,
                "name": "New Google User"}

    monkeypatch.setattr(google_oidc, "exchange_code", fake_exchange)
    monkeypatch.setattr(google_oidc, "validate_id_token", fake_validate)

    r = await client.get("/api/v1/auth/google/start", follow_redirects=False)
    state = client.cookies.get("cdap_oauth_state")

    r = await client.get(
        "/api/v1/auth/google/callback",
        params={"code": "abc", "state": state},
        follow_redirects=False,
    )
    assert r.status_code == 302
    assert client.cookies.get("cdap_refresh")


async def test_google_callback_does_not_auto_merge(client, emails, monkeypatch):
    # Register a normal user first
    await client.post("/api/v1/auth/register", json={
        "email": "merge@example.com", "full_name": "M", "password": "P@ssw0rd!",
    })

    async def fake_exchange(code, verifier):
        return {"id_token": "fake"}

    async def fake_validate(id_token, access_token=None):
        return {"sub": "google-sub-merge", "email": "merge@example.com",
                "email_verified": True, "name": "M"}

    monkeypatch.setattr(google_oidc, "exchange_code", fake_exchange)
    monkeypatch.setattr(google_oidc, "validate_id_token", fake_validate)

    await client.get("/api/v1/auth/google/start", follow_redirects=False)
    state = client.cookies.get("cdap_oauth_state")
    r = await client.get(
        "/api/v1/auth/google/callback",
        params={"code": "abc", "state": state},
        follow_redirects=False,
    )
    assert r.status_code == 409
    assert r.json()["error"]["code"] == "account_exists"