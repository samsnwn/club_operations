"""Application settings, loaded from environment variables and a local `.env`.

Credentials and real club data must never be committed; `.env` is gitignored.
"""

from functools import lru_cache
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from pydantic import field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=".env", env_file_encoding="utf-8", extra="ignore"
    )

    app_name: str = "Blue Velvet API"
    # SQLite for now; a relative path resolves against the working directory.
    database_url: str = "sqlite:///./blue_velvet.db"
    api_v1_prefix: str = "/api/v1"
    invoice_service_url: str = "http://localhost:8081"
    invoice_service_token: str = "development-invoice-service-token"

    # Internal auth: opaque database sessions in an HttpOnly cookie.
    session_ttl_hours: int = 12
    # Set true once the app is served over HTTPS.
    session_cookie_secure: bool = False
    # Comma-separated browser origins allowed to send state-changing requests.
    # Same-origin requests are always allowed; the dev frontend is the default.
    allowed_origins: str = "http://localhost:5173"

    # Failed sign-ins tolerated within the window before further attempts are
    # refused (429), counted per account name and per client address.
    login_failure_window_minutes: int = 15
    login_max_failures_per_account: int = 10
    login_max_failures_per_address: int = 30

    # IANA zone the club works in; events are entered in it and stored as UTC.
    club_timezone: str = "Europe/Berlin"

    @field_validator("club_timezone")
    @classmethod
    def _known_timezone(cls, value: str) -> str:
        try:
            ZoneInfo(value)
        except (ValueError, ZoneInfoNotFoundError) as exc:
            raise ValueError(f"Unknown timezone: {value}") from exc
        return value


@lru_cache
def get_settings() -> Settings:
    return Settings()
