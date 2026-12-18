import httpx
import pytest

from app.core.config import get_settings
from app.services.email.resend import ResendEmailProvider


async def test_resend_posts_expected_payload(monkeypatch):
    s = get_settings()
    monkeypatch.setattr(s, "resend_api_key", "re_test_123")
    monkeypatch.setattr(s, "resend_endpoint", "https://api.resend.test/emails")
    monkeypatch.setattr(s, "email_from", "no-reply@example.test")

    captured: dict = {}

    class FakeAsyncClient:
        def __init__(self, *_, **__):
            pass

        async def __aenter__(self):
            return self

        async def __aexit__(self, *a):
            pass

        async def post(self, url, headers=None, json=None):
            captured["url"] = url
            captured["headers"] = headers
            captured["json"] = json
            return httpx.Response(200, json={"id": "email_abc"}, request=httpx.Request("POST", url))

    monkeypatch.setattr("app.services.email.resend.httpx.AsyncClient", FakeAsyncClient)

    await ResendEmailProvider().send(
        to="user@example.com", subject="Hello", body_text="Plain body", body_html="<p>HTML</p>"
    )

    assert captured["url"] == "https://api.resend.test/emails"
    assert captured["headers"]["Authorization"] == "Bearer re_test_123"
    assert captured["json"]["from"] == "no-reply@example.test"
    assert captured["json"]["to"] == ["user@example.com"]


async def test_resend_raises_on_4xx(monkeypatch):
    s = get_settings()
    monkeypatch.setattr(s, "resend_api_key", "re_test_123")

    class FakeAsyncClient:
        def __init__(self, *_, **__):
            pass

        async def __aenter__(self):
            return self

        async def __aexit__(self, *a):
            pass

        async def post(self, url, headers=None, json=None):
            return httpx.Response(401, text="invalid key", request=httpx.Request("POST", url))

    monkeypatch.setattr("app.services.email.resend.httpx.AsyncClient", FakeAsyncClient)

    with pytest.raises(RuntimeError, match="Resend API error 401"):
        await ResendEmailProvider().send(to="u@e.com", subject="s", body_text="b")
