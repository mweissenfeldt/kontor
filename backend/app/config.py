from functools import lru_cache

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_prefix="KONTOR_", env_file=".env", extra="ignore")

    database_url: str = "postgresql+psycopg://kontor:kontor@localhost:5432/kontor"

    # Public origin of the web app; used for passkeys and cookie security.
    origin: str = "http://localhost:5180"
    rp_id: str = "localhost"
    rp_name: str = "Kontor"

    session_days: int = 30
    pending_session_minutes: int = 10
    login_max_failures: int = 5
    login_lock_minutes: int = 15

    @property
    def secure_cookies(self) -> bool:
        return self.origin.startswith("https://")


@lru_cache
def get_settings() -> Settings:
    return Settings()
