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

    # Paperless-ngx: internal URL for the API, public URL for links in the browser.
    paperless_url: str | None = None
    paperless_public_url: str | None = None
    paperless_token: str | None = None

    # Radicale (CalDAV): reminder tasks for deadlines, one collection for Kontor.
    caldav_url: str | None = None
    caldav_user: str | None = None
    caldav_password: str | None = None
    caldav_collection: str | None = None
    reminder_days_first: int = 30
    reminder_days_second: int = 7

    # Bearer token for machine access (n8n) to /api/integrations/*.
    service_token: str | None = None
    # Background worker for the sync queue; off in tests and when nothing is configured.
    worker_enabled: bool = False
    worker_interval_seconds: int = 300

    # Reading documents (Phase 5): Ollama in the own network first, Claude API as
    # fallback. Mode "auto" tries both in that order; "ollama" / "claude" use one.
    extraction_mode: str = "auto"
    extraction_threshold: float = 0.6
    ollama_url: str | None = None
    ollama_model: str = "gemma3:4b"
    ollama_num_ctx: int = 8192
    ollama_text_budget: int = 12_000
    # Tariff comparison: Hermes agent (OpenAI-compatible API server, web search).
    hermes_url: str | None = None  # e.g. http://hermes:8642/v1
    hermes_key: str | None = None
    hermes_timeout_seconds: int = 600
    anthropic_api_key: str | None = None
    claude_model: str = "claude-opus-5-5"

    @property
    def paperless_enabled(self) -> bool:
        return bool(self.paperless_url and self.paperless_token)

    @property
    def caldav_enabled(self) -> bool:
        return bool(
            self.caldav_url and self.caldav_user and self.caldav_password and self.caldav_collection
        )

    @property
    def secure_cookies(self) -> bool:
        return self.origin.startswith("https://")


@lru_cache
def get_settings() -> Settings:
    return Settings()
