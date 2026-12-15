import hmac
import secrets

from fastapi import Request

from app.core.config import get_settings
from app.core.errors import AppError


def generate_csrf_token() -> str:
    return secrets.token_urlsafe(32)


def verify_csrf_double_submit(request: Request) -> None:
    s = get_settings()
    if not s.csrf_enforced:
        return
    cookie = request.cookies.get(s.csrf_cookie_name)
    header = request.headers.get("x-csrf-token")
    if not cookie or not header:
        raise AppError("csrf_missing", "CSRF token missing", status_code=403)
    if not hmac.compare_digest(cookie, header):
        raise AppError("csrf_mismatch", "CSRF token mismatch", status_code=403)


def verify_origin(request: Request) -> None:
    s = get_settings()
    if not s.csrf_enforced:
        return
    origin = request.headers.get("origin") or request.headers.get("referer") or ""
    if not origin.startswith(s.frontend_origin):
        raise AppError("origin_invalid", "Invalid origin", status_code=403)