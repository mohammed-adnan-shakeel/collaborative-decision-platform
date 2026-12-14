import os

os.environ.setdefault("CDAP_DATABASE_URL", "postgresql+asyncpg://postgres:postgres@localhost:5432/cdap")
os.environ.setdefault("CDAP_JWT_SECRET", "test-secret-value")
os.environ.setdefault("CDAP_OTP_PEPPER", "test-pepper-value")
os.environ.setdefault("CDAP_ENVIRONMENT", "test")
os.environ.setdefault("CDAP_LOG_LEVEL", "WARNING")

import pytest
import pytest_asyncio
from alembic import command
from alembic.config import Config
from httpx import ASGITransport, AsyncClient
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine
from sqlalchemy.pool import NullPool

from app.core.config import get_settings
from app.db.session import get_session
from app.main import create_app


@pytest.fixture(scope="session", autouse=True)
def migrated_db():
    cfg = Config("alembic.ini")
    command.upgrade(cfg, "head")
    yield


@pytest_asyncio.fixture(scope="session")
async def engine(migrated_db):
    s = get_settings()
    eng = create_async_engine(s.database_url, poolclass=NullPool)
    yield eng
    await eng.dispose()


@pytest_asyncio.fixture
async def db_session(engine):
    conn = await engine.connect()
    trans = await conn.begin()
    session = AsyncSession(bind=conn, expire_on_commit=False)
    try:
        yield session
    finally:
        await session.close()
        await trans.rollback()
        await conn.close()


@pytest_asyncio.fixture
async def client(db_session):
    app = create_app()

    async def _override():
        yield db_session

    app.dependency_overrides[get_session] = _override
    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as c:
        yield c