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

    # Phase 2: cookies / CSRF
    frontend_origin: str = "http://localhost:5173"
    cookie_domain: str | None = None
    cookie_secure: bool = True
    refresh_cookie_name: str = "cdap_refresh"
    csrf_cookie_name: str = "cdap_csrf"
    csrf_enforced: bool = True

    # Phase 2: OTP / reset
    otp_ttl_seconds: int = 600
    otp_max_attempts: int = 5
    password_reset_ttl_seconds: int = 3600

    # Phase 2: email
    email_provider: Literal["mailpit", "memory", "resend"] = "mailpit"
    resend_api_key: str = ""
    resend_endpoint: str = "https://api.resend.com/emails"
    email_from: str = "no-reply@decisions.adnanshakeel.dev"
    mailpit_host: str = "localhost"
    mailpit_port: int = 1025

    # Phase 2: turnstile
    turnstile_enabled: bool = True
    turnstile_login_required: bool = False
    turnstile_secret: str = ""

    # Phase 2: google
    google_enabled: bool = False
    google_client_id: str = ""
    google_client_secret: str = ""
    google_redirect_uri: str = "http://localhost:8000/api/v1/auth/google/callback"

    # Phase 2: rate limits (per minute)
    rate_limit_register: int = 5
    rate_limit_login: int = 5
    rate_limit_otp: int = 10
    rate_limit_password_reset: int = 5
    rate_limit_refresh: int = 20

    # Phase 4: decision policy
    decision_quota_per_org: int = 300
    decision_body_max_bytes: int = 20480
    decision_title_max_chars: int = 500
    decision_tag_max_chars: int = 50
    decision_max_tags: int = 20

    # Phase 6: comments
    comment_body_max_chars: int = 5000

    # Phase 6: public sharing
    public_slug_bytes: int = 16  # 128 bits → ~22 base64url chars

    # Phase 6: export
    export_schema_version: str = "cdap.decision.export.v1"

        # Phase 8: proxy / production hardening
    trusted_proxies: list[str] = Field(default_factory=list)  # e.g. ["10.0.0.0/8"]

    # Phase 8: production safety assertions
    require_https_cookies: bool = True
    min_jwt_secret_length: int = 32
    min_otp_pepper_length: int = 32

    # Phase 8: security header toggles (defaults align with prod)
    security_headers_enabled: bool = True
    
    def model_post_init(self, __context) -> None:
        import logging
        log = logging.getLogger(__name__)

        if self.environment == "production":
            errors: list[str] = []
            if self.email_provider == "resend" and not self.resend_api_key:
                errors.append("resend_api_key required when email_provider=resend")
            if len(self.jwt_secret) < self.min_jwt_secret_length:
                errors.append(f"jwt_secret must be >= {self.min_jwt_secret_length} chars")
            if len(self.otp_pepper) < self.min_otp_pepper_length:
                errors.append(f"otp_pepper must be >= {self.min_otp_pepper_length} chars")
            if not self.database_url.startswith(("postgresql+asyncpg://",)):
                errors.append("database_url must use postgresql+asyncpg://")
            if self.cookie_secure is False:
                errors.append("cookie_secure must be True in production")
            if self.debug:
                errors.append("debug must be False in production")
            if self.turnstile_enabled and not self.turnstile_secret:
                errors.append("turnstile_secret required when turnstile_enabled=true")
            if self.google_enabled and (not self.google_client_id or not self.google_client_secret):
                errors.append("google_client_id/secret required when google_enabled=true")
            if not self.frontend_origin.startswith("https://"):
                errors.append("frontend_origin must be https:// in production")
            if errors:
                raise ValueError("Production config errors: " + "; ".join(errors))
            # Non-fatal warnings
            if self.email_provider == "memory":
                log.warning("email_provider=memory in production — emails will not be delivered")
            if "*" in (self.cors_origins or []):
                log.warning("cors_origins contains '*' in production")

@lru_cache
def get_settings() -> Settings:
    return Settings()  # type: ignore[call-arg]