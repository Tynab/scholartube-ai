from __future__ import annotations

from functools import lru_cache
from typing import Any
from urllib.parse import quote_plus

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict

LOCAL_ENVIRONMENTS = {"development", "dev", "local", "test"}
INSECURE_SECRET_KEYS = {"", "dev-scholar-tube-edu-change-me", "change-me-in-production"}
MIN_SECRET_KEY_LENGTH = 32


def _split_csv(value: str | None) -> list[str]:
    return [item.strip() for item in (value or "").split(",") if item.strip()]


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8", extra="ignore", env_ignore_empty=True)

    app_name: str = Field(default="ScholarTube Edu", alias="APP_NAME")
    environment: str = Field(default="development", alias="ENVIRONMENT")
    backend_cors_origins: str = Field(
        default="http://localhost:3000,http://127.0.0.1:3000",
        alias="BACKEND_CORS_ORIGINS",
    )
    secret_key: str = Field(default="dev-scholar-tube-edu-change-me", alias="SECRET_KEY")
    access_token_expire_minutes: int = Field(default=1440, ge=5, alias="ACCESS_TOKEN_EXPIRE_MINUTES")

    # Demo accounts use a public password, so they are only created in local environments
    # unless SEED_DEMO_DATA is set explicitly.
    seed_demo_data: bool | None = Field(default=None, alias="SEED_DEMO_DATA")
    db_auto_migrate: bool = Field(default=True, alias="DB_AUTO_MIGRATE")

    login_max_attempts: int = Field(default=10, ge=1, alias="LOGIN_MAX_ATTEMPTS")
    login_window_minutes: int = Field(default=15, ge=1, alias="LOGIN_WINDOW_MINUTES")
    ai_requests_per_hour: int = Field(default=30, ge=1, alias="AI_REQUESTS_PER_HOUR")

    ai_provider: str = Field(default="groq", alias="AI_PROVIDER")
    groq_api_key: str | None = Field(default=None, alias="GROQ_API_KEY")
    groq_model: str = Field(default="openai/gpt-oss-20b", alias="GROQ_MODEL")
    groq_allowed_models: str = Field(default="", alias="GROQ_ALLOWED_MODELS")
    openai_api_key: str | None = Field(default=None, alias="OPENAI_API_KEY")
    openai_model: str = Field(default="gpt-5-mini", alias="OPENAI_MODEL")
    openai_allowed_models: str = Field(default="", alias="OPENAI_ALLOWED_MODELS")
    ai_request_timeout_seconds: float = Field(default=90, gt=0, alias="AI_REQUEST_TIMEOUT_SECONDS")
    ai_max_map_calls: int = Field(default=12, ge=1, le=50, alias="AI_MAX_MAP_CALLS")
    ai_max_concurrency: int = Field(default=4, ge=1, le=16, alias="AI_MAX_CONCURRENCY")

    youtube_proxy_url: str | None = Field(default=None, alias="YOUTUBE_PROXY_URL")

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

    @property
    def should_seed_demo_data(self) -> bool:
        return self.is_local_environment if self.seed_demo_data is None else self.seed_demo_data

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
        return _split_csv(self.backend_cors_origins)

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
    def database_kind(self) -> str:
        return "sqlite" if self.sqlalchemy_database_uri.startswith("sqlite") else "postgres"

    @property
    def system_status(self) -> dict[str, Any]:
        return {
            "environment": self.environment,
            "database": self.database_kind,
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

    def allowed_models_for(self, provider: str) -> list[str]:
        """The default model plus any extra models an operator allowed for this provider."""
        extra = self.openai_allowed_models if provider == "openai" else self.groq_allowed_models
        models = [self.default_model_for(provider), *_split_csv(extra)]
        return list(dict.fromkeys(models))


@lru_cache
def get_settings() -> Settings:
    return Settings()
