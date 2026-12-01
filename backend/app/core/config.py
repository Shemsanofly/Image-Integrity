"""Application configuration.

All settings can be supplied through environment variables prefixed with ``IIS_`` or a ``.env`` file in
the backend directory. Paths that are relative are resolved against the backend directory, so the
application behaves the same regardless of the working directory it is started from.
"""

from __future__ import annotations

from functools import lru_cache
from pathlib import Path

from pydantic import Field, SecretStr, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

BACKEND_DIR = Path(__file__).resolve().parents[2]


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_prefix="IIS_",
        env_file=BACKEND_DIR / ".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    app_name: str = "Image Integrity"
    environment: str = Field(default="development", description="development | test | production")

    # --- Locations (kept outside any public web directory) -------------------------------------------
    storage_dir: Path = Path("storage")
    database_path: Path = Path("data/image_integrity.db")
    signing_key_path: Path = Path("keys/reference_signing_key.pem")

    # --- Signing key protection -------------------------------------------------------------------------
    signing_key_passphrase: SecretStr | None = None
    auto_generate_signing_key: bool = True

    # --- Upload and decoding limits ---------------------------------------------------------------------
    max_upload_bytes: int = Field(default=20 * 1024 * 1024, gt=0)
    max_image_pixels: int = Field(default=50_000_000, gt=0)
    decode_timeout_seconds: float = Field(default=15.0, gt=0)
    decode_memory_limit_mb: int = Field(default=1024, ge=128)
    decode_cpu_limit_seconds: int = Field(default=10, ge=1)
    max_attack_output_bytes: int = Field(default=100 * 1024 * 1024, gt=0)

    # --- HTTP -------------------------------------------------------------------------------------------
    cors_origins: list[str] = ["http://localhost:5173", "http://127.0.0.1:5173"]
    api_token: SecretStr | None = Field(
        default=None,
        description="If set, mutating endpoints require 'Authorization: Bearer <token>'.",
    )

    @field_validator("storage_dir", "database_path", "signing_key_path", mode="after")
    @classmethod
    def _resolve_relative_to_backend(cls, value: Path) -> Path:
        value = value.expanduser()
        if not value.is_absolute():
            value = BACKEND_DIR / value
        return value.resolve()

    @property
    def database_url(self) -> str:
        return f"sqlite:///{self.database_path}"

    @property
    def signing_public_key_path(self) -> Path:
        return self.signing_key_path.with_suffix(".pub")

    @property
    def auth_enabled(self) -> bool:
        return self.api_token is not None and bool(self.api_token.get_secret_value())


@lru_cache
def get_settings() -> Settings:
    return Settings()
