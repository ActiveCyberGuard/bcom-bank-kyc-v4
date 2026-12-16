from functools import lru_cache

import base64

from pydantic import Field, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """All configuration comes from the environment. No secrets in code."""

    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    app_env: str = "development"
    database_url: str
    secret_key: str = Field(min_length=32)
    jwt_issuer: str = "bcom-digital-kyc"
    access_token_minutes: int = 30
    max_failed_logins: int = 5
    lockout_minutes: int = 15
    login_rate_limit_per_minute: int = 10
    docs_enabled: bool = True
    cors_origins: str = ""
    field_encryption_key: str  # base64 (urlsafe) of 32 random bytes
    upload_dir: str = "./uploads"
    github_repository: str = ""  # "owner/repo", enables the live pipeline dashboard
    github_token: str = (
        ""  # optional, only needed for private repos / higher rate limits
    )
    max_upload_bytes: int = 5 * 1024 * 1024
    high_value_threshold: int = 5_000_000  # BDT 50 lakh: transfers/withdrawals at or above this are screened first

    @field_validator("field_encryption_key")
    @classmethod
    def _check_key(cls, v: str) -> str:
        try:
            ok = len(base64.urlsafe_b64decode(v)) == 32
        except Exception:
            ok = False
        if not ok:
            raise ValueError(
                "FIELD_ENCRYPTION_KEY must be urlsafe-base64 of exactly 32 bytes"
            )
        return v

    @property
    def is_production(self) -> bool:
        return self.app_env == "production"

    @property
    def cors_list(self) -> list[str]:
        return [o.strip() for o in self.cors_origins.split(",") if o.strip()]


@lru_cache
def get_settings() -> Settings:
    return Settings()  # type: ignore[call-arg]
