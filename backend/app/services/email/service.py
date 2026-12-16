import asyncio
import logging

from app.core.config import get_settings
from app.services.email.base import EmailProvider
from app.services.email.mailpit import MailpitEmailProvider
from app.services.email.memory import MemoryEmailProvider
from app.services.email.resend import ResendEmailProvider

logger = logging.getLogger(__name__)
_provider: EmailProvider | None = None


def get_provider() -> EmailProvider:
    global _provider
    if _provider is None:
        s = get_settings()
        if s.email_provider == "memory":
            _provider = MemoryEmailProvider()
        elif s.email_provider == "resend":
            _provider = ResendEmailProvider()
        else:
            _provider = MailpitEmailProvider()
    return _provider


def set_provider_for_tests(provider: EmailProvider) -> None:
    global _provider
    _provider = provider


async def send_email_with_retry(to: str, subject: str, text: str, html: str | None = None, max_attempts: int = 2) -> bool:
    for attempt in range(max_attempts):
        try:
            await get_provider().send(to, subject, text, html)
            logger.info("email_sent", extra={"to_domain": to.split("@")[-1] if "@" in to else "", "subject": subject})
            return True
        except Exception as exc:
            logger.warning("email_send_failed", extra={"attempt": attempt + 1, "error": str(exc)})
            if attempt < max_attempts - 1:
                await asyncio.sleep(0.3)
    logger.error("email_send_final_failure", extra={"subject": subject})
    return False


def otp_email_body(otp: str) -> tuple[str, str]:
    return (
        f"Your CDAP verification code is: {otp}\n\nThis code expires in 10 minutes.",
        f"<p>Your CDAP verification code is:</p><h1>{otp}</h1><p>This code expires in 10 minutes.</p>",
    )


def password_reset_email_body(token: str) -> tuple[str, str]:
    return (
        f"Reset your CDAP password using this token:\n\n{token}\n\nThis token expires in 1 hour.",
        f"<p>Reset your CDAP password:</p><p><code>{token}</code></p><p>This token expires in 1 hour.</p>",
    )
