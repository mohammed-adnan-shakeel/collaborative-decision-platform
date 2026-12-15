from datetime import datetime, timedelta, timezone

from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.errors import AppError


async def check_rate_limit(session: AsyncSession, key: str, limit: int, window_seconds: int = 60) -> None:
    now = datetime.now(timezone.utc)
    bucket = int(now.timestamp() // window_seconds)
    bucket_key = f"{key}:{bucket}"
    expires_at = now + timedelta(seconds=window_seconds * 2)
    result = await session.execute(
        text("""
            INSERT INTO rate_limit_buckets (key, count, expires_at)
            VALUES (:key, 1, :expires_at)
            ON CONFLICT (key) DO UPDATE SET count = rate_limit_buckets.count + 1
            RETURNING count
        """),
        {"key": bucket_key, "expires_at": expires_at},
    )
    if result.scalar_one() > limit:
        raise AppError("rate_limit_exceeded", "Too many requests. Please try again later.", status_code=429)