from email.message import EmailMessage

import aiosmtplib

from app.core.config import get_settings
from app.services.email.base import EmailProvider


class MailpitEmailProvider(EmailProvider):
    async def send(self, to: str, subject: str, body_text: str, body_html: str | None = None) -> None:
        s = get_settings()
        msg = EmailMessage()
        msg["From"] = s.email_from
        msg["To"] = to
        msg["Subject"] = subject
        msg.set_content(body_text)
        if body_html:
            msg.add_alternative(body_html, subtype="html")
        await aiosmtplib.send(msg, hostname=s.mailpit_host, port=s.mailpit_port, start_tls=False)