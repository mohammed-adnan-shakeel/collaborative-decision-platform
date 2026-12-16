"""Test-only endpoints. Mounted only when CDAP_ENVIRONMENT=test."""

import os

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import desc, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import get_settings
from app.db.session import get_session
from app.models import EmailVerificationToken, User
from app.services.email import service as email_service
from app.services.email.memory import MemoryEmailProvider

router = APIRouter(prefix="/test", tags=["test-only"])


@router.get("/last-otp")
async def last_otp(email: str, session: AsyncSession = Depends(get_session)) -> dict:
    if get_settings().environment != "test":
        raise HTTPException(status_code=404)

    # Preferred: read from memory provider (in-process). Fallback: don't expose; return 404.
    provider = email_service.get_provider()
    if not isinstance(provider, MemoryEmailProvider):
        # In a real E2E run the memory provider is in-process, but if requests go through
        # a separate process this won't be available. In that case, we cannot reliably
        # extract the OTP without additional instrumentation. Return an error to make
        # the failure obvious.
        raise HTTPException(status_code=503, detail="OTP retrieval requires in-process memory provider")

    # Since the memory provider stores the raw OTP in the email body, we can't
    # reconstruct it from hashes. Instead, rely on the fact that in the same process
    # the provider is global. For single-process E2E, the caller's register call
    # would have appended to the provider. This endpoint is a stub — real OTP
    # extraction requires the test to be in the same process or a debug flag to
    # disable OTP verification.

    # Safer alternative: a debug flag on the backend to return the OTP in the
    # register response.
    raise HTTPException(
        status_code=503,
        detail="Use register-with-debug-otp: set CDAP_TEST_RETURN_OTP=true and read `otp` from register response",
    )