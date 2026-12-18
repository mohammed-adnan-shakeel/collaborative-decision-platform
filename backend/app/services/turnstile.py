import logging

import httpx

from app.core.config import get_settings
from app.core.errors import AppError

logger = logging.getLogger(__name__)
VERIFY_URL = "https://challenges.cloudflare.com/turnstile/v0/siteverify"


async def verify_turnstile(token: str | None, remote_ip: str | None = None) -> None:
    s = get_settings()
    if not s.turnstile_enabled:
        return
    if not token:
        raise AppError("turnstile_missing", "Turnstile token required", status_code=400)
    payload = {"secret": s.turnstile_secret, "response": token}
    if remote_ip:
        payload["remoteip"] = remote_ip
    try:
        async with httpx.AsyncClient(timeout=5.0) as client:
            resp = await client.post(VERIFY_URL, data=payload)
            data = resp.json()
    except Exception as exc:
        logger.error("turnstile_error", extra={"error": str(exc)})
        raise AppError("turnstile_unreachable", "Turnstile verification unavailable", status_code=503) from exc
    if not data.get("success"):
        raise AppError("turnstile_invalid", "Turnstile verification failed", status_code=400)