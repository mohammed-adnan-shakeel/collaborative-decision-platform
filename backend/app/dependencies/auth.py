import uuid
from datetime import datetime, timezone

from fastapi import Depends, Header
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.errors import AppError
from app.core.security import decode_access_token
from app.db.session import get_session
from app.models import User, UserSession


async def get_current_session(
    authorization: str | None = Header(default=None),
    session: AsyncSession = Depends(get_session),
) -> tuple[User, UserSession]:
    if not authorization or not authorization.startswith("Bearer "):
        raise AppError("unauthenticated", "Authentication required", status_code=401)
    payload = decode_access_token(authorization.split(" ", 1)[1])
    if not payload:
        raise AppError("invalid_token", "Invalid token", status_code=401)
    try:
        user_id = uuid.UUID(payload["sub"])
        session_id = uuid.UUID(payload["sid"])
    except (KeyError, ValueError, TypeError):
        raise AppError("invalid_token", "Invalid token", status_code=401)
    sess = (
        await session.execute(select(UserSession).where(UserSession.id == session_id))
    ).scalar_one_or_none()
    if not sess or sess.revoked_at or sess.expires_at < datetime.now(timezone.utc):
        raise AppError("session_invalid", "Session invalid", status_code=401)
    user = (await session.execute(select(User).where(User.id == user_id))).scalar_one_or_none()
    if not user or user.status != "active":
        raise AppError("unauthorized", "Unauthorized", status_code=401)
    return user, sess


async def get_current_user(ctx: tuple[User, UserSession] = Depends(get_current_session)) -> User:
    return ctx[0]


async def require_verified_email(user: User = Depends(get_current_user)) -> User:
    if not user.is_email_verified:
        raise AppError("email_not_verified", "Email not verified", status_code=403)
    return user