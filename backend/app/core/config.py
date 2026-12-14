from functools import lru_cache
from typing import Literal

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_prefix="CDAP_", env_file=".env", case_sensitive=False, extra="ignore"
    )

    app_name: str = "CDAP"
    environment: Literal["development", "test", "production"] = "development"
    debug: bool = False
    log_level: str = "INFO"

    database_url: str = Field(..., min_length=1)
    database_pool_size: int = 5
    database_max_overflow: int = 10

    jwt_secret: str = Field(..., min_length=8)
    jwt_algorithm: str = "HS256"
    access_token_ttl_seconds: int = 900
    refresh_token_ttl_seconds: int = 604800

    otp_pepper: str = Field(..., min_length=8)
    cors_origins: list[str] = Field(default_factory=list)


@lru_cache
def get_settings() -> Settings:
    return Settings()  # type: ignore[call-arg]