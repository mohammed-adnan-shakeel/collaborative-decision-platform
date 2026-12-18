"""Resend transactional email provider."""

import logging

import httpx

from app.core.config import get_settings
from app.services.email.base import EmailProvider

logger = logging.getLogger(__name__)


class ResendEmailProvider(EmailProvider):
    async def send(self, to: str, subject: str, body_text: str, body_html: str | None = None) -> None:
        s = get_settings()
        if not s.resend_api_key:
            raise RuntimeError("CDAP_RESEND_API_KEY is not set")

        payload: dict = {
            "from": s.email_from,
            "to": [to],
            "subject": subject,
            "text": body_text,
        }
        if body_html:
            payload["html"] = body_html

        async with httpx.AsyncClient(timeout=10.0) as client:
            resp = await client.post(
                s.resend_endpoint,
                headers={
                    "Authorization": f"Bearer {s.resend_api_key}",
                    "Content-Type": "application/json",
                },
                json=payload,
            )
        if resp.status_code >= 400:
            logger.error(
                "resend_send_failed",
                extra={"status": resp.status_code, "to_domain": to.split("@")[-1] if "@" in to else ""},
            )
            raise RuntimeError(f"Resend API error {resp.status_code}: {resp.text[:200]}")
