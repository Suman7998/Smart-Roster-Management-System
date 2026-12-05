from functools import lru_cache
from pathlib import Path

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=Path(__file__).resolve().parents[3] / ".env", extra="ignore")

    app_name: str = "Smart Roster Management System"
    app_env: str = "development"
    database_url: str = "postgresql+psycopg://roster:roster@localhost:5432/smart_roster"
    secret_key: str = "development-only-change-me"
    auth_mode: str = "local"
    local_auth_secret: str = "development-only-secret-change-me-32-bytes-minimum"
    supabase_url: str | None = None
    supabase_jwt_secret: str | None = None
    frontend_origins: str = "http://localhost:5173"

    @property
    def origins(self) -> list[str]:
        return [origin.strip() for origin in self.frontend_origins.split(",") if origin.strip()]


@lru_cache
def get_settings() -> Settings:
    return Settings()


settings = get_settings()
