"""Test-only endpoints. Every handler returns 404 unless CDAP_ENVIRONMENT=test."""

from fastapi import APIRouter, HTTPException

from app.core.config import get_settings
from app.services.email import service as email_service
from app.services.email.memory import MemoryEmailProvider

router = APIRouter(prefix="/test", tags=["test-only"])


def _guard() -> MemoryEmailProvider:
    if get_settings().environment != "test":
        raise HTTPException(status_code=404)
    provider = email_service.get_provider()
    if not isinstance(provider, MemoryEmailProvider):
        raise HTTPException(status_code=503, detail="requires CDAP_EMAIL_PROVIDER=memory")
    return provider


@router.get("/last-email")
async def last_email(to: str) -> dict:
    provider = _guard()
    for sent in reversed(provider.sent):
        if sent["to"].lower() == to.lower():
            return sent
    raise HTTPException(status_code=404, detail="no email for that address")
