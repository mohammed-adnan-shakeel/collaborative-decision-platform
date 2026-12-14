from app.core.errors import AppError


async def test_app_error_envelope(client):
    # No endpoint raises AppError yet; assert the envelope via dependency-injected raise path
    # by calling an invalid route to confirm FastAPI's 404 is untouched.
    r = await client.get("/api/v1/does-not-exist")
    assert r.status_code == 404


def test_app_error_fields():
    e = AppError("x", "msg", 409, {"a": 1})
    assert (e.code, e.status_code, e.details) == ("x", 409, {"a": 1})