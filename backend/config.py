"""Application configuration via environment variables (Pydantic Settings)."""

from __future__ import annotations

from functools import lru_cache
from pathlib import Path
from typing import Literal

from pydantic import Field, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

_PROJECT_ROOT = Path(__file__).resolve().parent.parent


class Settings(BaseSettings):
    """Typed, validated configuration for TalentOps AI."""

    model_config = SettingsConfigDict(
        env_file=str(_PROJECT_ROOT / ".env"),
        env_file_encoding="utf-8",
        extra="ignore",
        case_sensitive=False,
    )

    app_env: Literal["development", "production", "test"] = "development"
    app_name: str = "TalentOps AI"
    app_version: str = "1.0.0"

    # Groq LLM settings
    groq_api_key: str = Field(default="", repr=False)
    groq_model: str = "openai/gpt-oss-120b"
    groq_fallback_model: str = "openai/gpt-oss-20b"
    groq_temperature: float = Field(default=0.1, ge=0.0, le=1.5)
    groq_max_tokens: int = Field(default=1024, ge=64, le=8192)
    groq_timeout_seconds: float = Field(default=25.0, ge=2.0, le=120.0)
    groq_max_retries: int = Field(default=2, ge=0, le=5)

    # Usage limits & agent guardrails
    rate_limit_requests_per_minute: int = Field(default=30, ge=1, le=600)
    public_chat_rate_limit_per_minute: int = Field(default=8, ge=1, le=120)
    daily_token_budget: int = Field(default=200_000, ge=1_000, le=50_000_000)
    session_token_budget: int = Field(default=30_000, ge=500, le=1_000_000)
    max_demo_sessions: int = Field(default=100, ge=5, le=2000)
    demo_session_ttl_seconds: int = Field(default=1800, ge=60, le=86400)
    max_agent_tool_steps: int = Field(default=5, ge=1, le=12)

    # Security & auth
    api_auth_key: str = Field(default="", repr=False)
    # Explicit opt-in recruiter-accessible sandbox mode (ONLY active when DATA_BACKEND=demo!).
    # Keeps APP_ENV=production security headers, rate limits, HITL approvals, and admin auth active.
    public_demo_mode: bool = False
    cors_origins: str = (
        "http://localhost:5173,http://127.0.0.1:5173,"
        "http://localhost:8000,http://127.0.0.1:8000"
    )

    # Storage backend
    data_backend: Literal["demo", "google_sheets"] = "demo"
    google_sheet_id: str = Field(default="", repr=False)
    google_credentials_path: str = Field(default="", repr=False)

    # Server
    host: str = "127.0.0.1"
    port: int = Field(default=8000, ge=1, le=65535)
    log_level: Literal["DEBUG", "INFO", "WARNING", "ERROR"] = "INFO"

    @field_validator("groq_api_key", "api_auth_key", "google_sheet_id", "google_credentials_path")
    @classmethod
    def strip_whitespace(cls, v: str) -> str:
        return v.strip()

    @property
    def cors_origin_list(self) -> list[str]:
        return [o.strip() for o in self.cors_origins.split(",") if o.strip()]

    @property
    def has_groq_key(self) -> bool:
        return bool(self.groq_api_key)

    @property
    def is_production(self) -> bool:
        return self.app_env == "production"

    @property
    def effective_public_demo_mode(self) -> bool:
        """Public demo sandbox is strictly restricted to synthetic DATA_BACKEND=demo."""
        return bool(self.public_demo_mode and self.data_backend == "demo")

    @property
    def auth_required(self) -> bool:
        """Enforce API-key auth whenever not in explicit synthetic public demo mode."""
        if self.effective_public_demo_mode:
            return False
        return bool(self.api_auth_key) or self.is_production

    @property
    def admin_auth_required(self) -> bool:
        """Privileged admin endpoints always require API_AUTH_KEY in production or when configured."""
        return bool(self.api_auth_key) or self.is_production

    def safe_public_config(self) -> dict[str, object]:
        """Return non-sensitive runtime configuration safe for UI display."""
        return {
            "app_name": self.app_name,
            "app_version": self.app_version,
            "app_env": self.app_env,
            "data_backend": self.data_backend,
            "groq_configured": self.has_groq_key,
            "groq_model": self.groq_model,
            "groq_fallback_model": self.groq_fallback_model,
            "groq_temperature": self.groq_temperature,
            "groq_max_tokens": self.groq_max_tokens,
            "groq_timeout_seconds": self.groq_timeout_seconds,
            "groq_max_retries": self.groq_max_retries,
            "rate_limit_requests_per_minute": self.rate_limit_requests_per_minute,
            "public_chat_rate_limit_per_minute": self.public_chat_rate_limit_per_minute,
            "daily_token_budget": self.daily_token_budget,
            "session_token_budget": self.session_token_budget,
            "max_agent_tool_steps": self.max_agent_tool_steps,
            "auth_required": self.auth_required,
            "admin_auth_required": self.admin_auth_required,
            "public_demo_mode": self.effective_public_demo_mode,
            "google_sheets_configured": bool(
                self.data_backend == "google_sheets"
                and self.google_sheet_id
                and self.google_credentials_path
            ),
        }


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    """Return cached Settings instance."""
    return Settings()
