import pytest
from pydantic import ValidationError

from app.core.config import Settings


def test_settings_loads(monkeypatch):
    monkeypatch.setenv("CDAP_DATABASE_URL", "postgresql+asyncpg://x:y@h:5432/d")
    monkeypatch.setenv("CDAP_JWT_SECRET", "abcdefgh")
    monkeypatch.setenv("CDAP_OTP_PEPPER", "abcdefgh")
    s = Settings()
    assert s.jwt_algorithm == "HS256"
    assert s.access_token_ttl_seconds == 900


def test_missing_secret_rejected(monkeypatch):
    monkeypatch.delenv("CDAP_JWT_SECRET", raising=False)
    monkeypatch.setenv("CDAP_DATABASE_URL", "postgresql+asyncpg://x:y@h:5432/d")
    monkeypatch.setenv("CDAP_OTP_PEPPER", "abcdefgh")
    with pytest.raises(ValidationError):
        Settings(_env_file=None)  # type: ignore[call-arg]