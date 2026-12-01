from __future__ import annotations

import os
from functools import lru_cache
from typing import Literal

from pydantic import Field, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """Application configuration validated from environment variables."""

    model_config = SettingsConfigDict(
        env_file=(".env", "../.env"),
        env_file_encoding="utf-8",
        extra="ignore",
        case_sensitive=False,
    )

    app_name: str = "DevPilot AI"
    app_version: str = "1.0.0"
    environment: Literal["development", "staging", "production", "test"] = "development"
    debug: bool = False
    log_level: str = "INFO"

    frontend_url: str = "http://localhost:5173"
    backend_url: str = "http://localhost:8000"
    cors_origins: str = "http://localhost:5173,http://127.0.0.1:5173"

    # Database & Caching
    database_url: str = "sqlite+aiosqlite:///./devpilot.db"
    use_pgvector: bool = False
    redis_url: str = "redis://localhost:6379/0"
    celery_broker_url: str = "redis://localhost:6379/1"
    celery_result_backend: str = "redis://localhost:6379/2"

    # Security
    secret_key: str = Field(
        default="dev-insecure-change-me-in-production-min-32-chars",
        min_length=16,
    )
    github_token_encryption_key: str = ""
    access_token_expire_minutes: int = 30
    refresh_token_expire_days: int = 7
    password_reset_expire_minutes: int = 30
    rate_limit_per_minute: int = 120
    rate_limit_auth_per_minute: int = 20
    rate_limit_ai_per_minute: int = 30
    max_request_bytes: int = 5 * 1024 * 1024  # 5 MB

    # GitHub
    github_client_id: str = ""
    github_client_secret: str = ""
    github_oauth_redirect_uri: str = "http://localhost:5173/oauth/github/callback"
    github_api_base_url: str = "https://api.github.com"

    # AI Provider Abstraction
    ai_provider: Literal["gemini", "openai"] = "gemini"
    gemini_api_key: str = ""
    gemini_model: str = "gemini-3.5-flash-lite"
    gemini_embedding_model: str = "gemini-embedding-001"

    openai_api_key: str = ""
    openai_model: str = "gpt-4o-mini"
    openai_embedding_model: str = "text-embedding-3-small"
    embedding_dimensions: int = 768

    ai_input_cost_per_1m_usd: float = 0.15
    ai_output_cost_per_1m_usd: float = 0.60

    # Isolated Test Execution
    enable_isolated_test_execution: bool = False
    test_sandbox_image: str = "python:3.12-slim"
    test_sandbox_timeout_seconds: int = 20
    test_sandbox_memory_limit: str = "256m"
    test_sandbox_cpu_quota: int = 50000

    # Observability
    otel_enabled: bool = False
    otel_service_name: str = "devpilot-ai-backend"
    otel_exporter_otlp_endpoint: str = ""

    @field_validator("database_url")
    @classmethod
    def normalize_database_url(cls, value: str) -> str:
        url = value.strip()
        if url.startswith("postgres://"):
            url = "postgresql+asyncpg://" + url[len("postgres://") :]
        elif url.startswith("postgresql://"):
            url = "postgresql+asyncpg://" + url[len("postgresql://") :]
        if url.startswith("postgresql+asyncpg://") and "sslmode=" in url:
            url = url.replace("sslmode=", "ssl=")
        return url

    @field_validator("secret_key")
    @classmethod
    def validate_secret_key(cls, value: str, info) -> str:
        env = info.data.get("environment", os.getenv("ENVIRONMENT", "development"))
        if env == "production" and (
            len(value) < 32 or "change-me" in value or "replace-with" in value
        ):
            raise ValueError(
                "SECRET_KEY must be a strong random value (>=32 chars) in production."
            )
        return value

    @property
    def cors_origin_list(self) -> list[str]:
        origins = [origin.strip() for origin in self.cors_origins.split(",") if origin.strip()]
        render_url = os.getenv("RENDER_EXTERNAL_URL", "").strip().rstrip("/")
        if render_url and render_url not in origins:
            origins.append(render_url)
        return origins

    @property
    def is_github_oauth_configured(self) -> bool:
        return bool(self.github_client_id.strip() and self.github_client_secret.strip())

    @property
    def embedding_model(self) -> str:
        if self.ai_provider == "openai":
            return self.openai_embedding_model
        return self.gemini_embedding_model

    @property
    def is_ai_configured(self) -> bool:
        if self.ai_provider == "gemini":
            return bool(self.gemini_api_key.strip())
        if self.ai_provider == "openai":
            return bool(self.openai_api_key.strip())
        return False


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    return Settings()
