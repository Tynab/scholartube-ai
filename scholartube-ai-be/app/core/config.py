from __future__ import annotations

from functools import lru_cache
from typing import Any
from urllib.parse import quote_plus

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict

LOCAL_ENVIRONMENTS = {"development", "dev", "local", "test"}
INSECURE_SECRET_KEYS = {"", "dev-scholar-tube-edu-change-me", "change-me-in-production"}
MIN_SECRET_KEY_LENGTH = 32


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8", extra="ignore")

    app_name: str = Field(default="ScholarTube Edu", alias="APP_NAME")
    environment: str = Field(default="development", alias="ENVIRONMENT")
    backend_cors_origins: str = Field(
        default="http://localhost:3000,http://127.0.0.1:3000",
        alias="BACKEND_CORS_ORIGINS",
    )
    secret_key: str = Field(default="dev-scholar-tube-edu-change-me", alias="SECRET_KEY")
    access_token_expire_minutes: int = Field(default=10080, alias="ACCESS_TOKEN_EXPIRE_MINUTES")

    ai_provider: str = Field(default="groq", alias="AI_PROVIDER")
    groq_api_key: str | None = Field(default=None, alias="GROQ_API_KEY")
    groq_model: str = Field(default="openai/gpt-oss-20b", alias="GROQ_MODEL")
    openai_api_key: str | None = Field(default=None, alias="OPENAI_API_KEY")
    openai_model: str = Field(default="gpt-5-mini", alias="OPENAI_MODEL")

    database_url: str | None = Field(default=None, alias="DATABASE_URL")
    db_host: str | None = Field(default=None, alias="DB_HOST")
    db_port: int = Field(default=5432, alias="DB_PORT")
    db_user: str | None = Field(default=None, alias="DB_USER")
    db_password: str | None = Field(default=None, alias="DB_PASSWORD")
    db_database: str | None = Field(default=None, alias="DB_DATABASE")
    db_ssl_mode: str | None = Field(default=None, alias="DB_SSL_MODE")
    sqlite_path: str = Field(default="./scholartube.db", alias="SQLITE_PATH")

    @property
    def is_local_environment(self) -> bool:
        return self.environment.strip().lower() in LOCAL_ENVIRONMENTS

    def validate_runtime(self) -> None:
        """Refuse to start outside local development with a missing or placeholder SECRET_KEY."""
        if self.is_local_environment:
            return
        if self.secret_key in INSECURE_SECRET_KEYS or len(self.secret_key) < MIN_SECRET_KEY_LENGTH:
            raise RuntimeError(
                f"SECRET_KEY must be set to a random value of at least {MIN_SECRET_KEY_LENGTH} characters "
                f"when ENVIRONMENT={self.environment!r}."
            )

    @property
    def cors_origins(self) -> list[str]:
        return [origin.strip() for origin in self.backend_cors_origins.split(",") if origin.strip()]

    @property
    def is_postgres_configured(self) -> bool:
        return all([self.db_host, self.db_user, self.db_password, self.db_database])

    @property
    def sqlalchemy_database_uri(self) -> str:
        if self.database_url:
            return self.database_url

        if self.is_postgres_configured:
            user = quote_plus(self.db_user or "")
            password = quote_plus(self.db_password or "")
            database = quote_plus(self.db_database or "")
            host = self.db_host or "localhost"
            url = f"postgresql+psycopg://{user}:{password}@{host}:{self.db_port}/{database}"
            if self.db_ssl_mode:
                url = f"{url}?sslmode={quote_plus(self.db_ssl_mode)}"
            return url

        return f"sqlite:///{self.sqlite_path}"

    @property
    def public_status(self) -> dict[str, Any]:
        database_kind = "sqlite" if self.sqlalchemy_database_uri.startswith("sqlite") else "postgres"
        return {
            "environment": self.environment,
            "database": database_kind,
            "ai_provider": self.ai_provider,
            "groq_configured": bool(self.groq_api_key),
            "openai_configured": bool(self.openai_api_key),
            "groq_model": self.groq_model,
            "openai_model": self.openai_model,
        }

    def default_model_for(self, provider: str | None = None) -> str:
        selected_provider = (provider or self.ai_provider).lower()
        if selected_provider == "openai":
            return self.openai_model
        return self.groq_model


@lru_cache
def get_settings() -> Settings:
    return Settings()
