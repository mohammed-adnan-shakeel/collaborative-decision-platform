from alembic.config import Config
from alembic.script import ScriptDirectory
from sqlalchemy import text


async def test_schema_at_head(db_session):
    cfg = Config("alembic.ini")
    head = ScriptDirectory.from_config(cfg).get_current_head()
    result = await db_session.execute(text("SELECT version_num FROM alembic_version"))
    assert result.scalar_one() == head


async def test_expected_tables_exist(db_session):
    result = await db_session.execute(
        text(
            "SELECT table_name FROM information_schema.tables "
            "WHERE table_schema='public' AND table_name IN "
            "('users','organizations','organization_members','organization_settings','audit_logs')"
        )
    )
    names = {row[0] for row in result}
    assert names == {
        "users",
        "organizations",
        "organization_members",
        "organization_settings",
        "audit_logs",
    }