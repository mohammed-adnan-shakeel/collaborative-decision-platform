import os

os.environ.setdefault("CDAP_DATABASE_URL", "postgresql+asyncpg://postgres:postgres@localhost:5432/cdap")
os.environ.setdefault("CDAP_JWT_SECRET", "test-secret-value")
os.environ.setdefault("CDAP_OTP_PEPPER", "test-pepper-value")
os.environ.setdefault("CDAP_ENVIRONMENT", "test")
os.environ.setdefault("CDAP_LOG_LEVEL", "WARNING")
os.environ.setdefault("CDAP_TURNSTILE_ENABLED", "false")
os.environ.setdefault("CDAP_EMAIL_PROVIDER", "memory")
os.environ.setdefault("CDAP_COOKIE_SECURE", "false")
os.environ.setdefault("CDAP_FRONTEND_ORIGIN", "http://test")
os.environ.setdefault("CDAP_GOOGLE_ENABLED", "true")
os.environ.setdefault("CDAP_GOOGLE_CLIENT_ID", "test-client")
os.environ.setdefault("CDAP_GOOGLE_CLIENT_SECRET", "test-secret")
os.environ.setdefault("CDAP_GOOGLE_REDIRECT_URI", "http://test/api/v1/auth/google/callback")

import pytest
import pytest_asyncio
from alembic import command
from alembic.config import Config
from httpx import ASGITransport, AsyncClient
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine
from sqlalchemy.pool import NullPool

from app.core.config import get_settings
from app.db.session import get_session
from app.main import create_app
from app.services.email import service as email_service
from app.services.email.memory import MemoryEmailProvider


@pytest.fixture(scope="session", autouse=True)
def migrated_db():
    cfg = Config("alembic.ini")
    command.upgrade(cfg, "head")
    yield


@pytest_asyncio.fixture(scope="session")
async def engine(migrated_db):
    eng = create_async_engine(get_settings().database_url, poolclass=NullPool)
    yield eng
    await eng.dispose()


@pytest_asyncio.fixture
async def db_session(engine):
    session_factory = async_sessionmaker(engine, expire_on_commit=False)
    async with session_factory() as session:
        yield session
    async with engine.begin() as conn:
        result = await conn.execute(
            text(
                "SELECT tablename FROM pg_tables "
                "WHERE schemaname = 'public' AND tablename != 'alembic_version'"
            )
        )
        tables = [row[0] for row in result]
        if tables:
            await conn.execute(
                text(f"TRUNCATE TABLE {', '.join(tables)} RESTART IDENTITY CASCADE")
            )


@pytest.fixture(autouse=True)
def emails():
    provider = MemoryEmailProvider()
    email_service.set_provider_for_tests(provider)
    yield provider


@pytest_asyncio.fixture
async def client(engine, db_session):
    app = create_app()
    session_factory = async_sessionmaker(engine, expire_on_commit=False)

    async def _override():
        async with session_factory() as session:
            yield session

    app.dependency_overrides[get_session] = _override
    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as c:
        yield c