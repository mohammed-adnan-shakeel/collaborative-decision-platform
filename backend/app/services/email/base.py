from abc import ABC, abstractmethod


class EmailProvider(ABC):
    @abstractmethod
    async def send(self, to: str, subject: str, body_text: str, body_html: str | None = None) -> None: ...