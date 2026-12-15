from app.services.email.base import EmailProvider


class MemoryEmailProvider(EmailProvider):
    def __init__(self) -> None:
        self.sent: list[dict] = []

    async def send(self, to: str, subject: str, body_text: str, body_html: str | None = None) -> None:
        self.sent.append({"to": to, "subject": subject, "body_text": body_text, "body_html": body_html})