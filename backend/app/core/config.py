"""Application configuration.

All settings can be supplied through environment variables prefixed with ``IIS_`` or a ``.env`` file in
the backend directory. Paths that are relative are resolved against the backend directory, so the
application behaves the same regardless of the working directory it is started from.
"""

from __future__ import annotations

from functools import lru_cache
from pathlib import Path

from pydantic import Field, SecretStr, field_validator, model_validator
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
    # Role tokens. If any is set, every role-specific endpoint requires "Authorization: Bearer <token>" and the
    # token decides the role. If none is set the server runs in local-lab mode (no authentication).
    api_token: SecretStr | None = Field(
        default=None, description="Admin / instructor token: full access to both workspaces."
    )
    attacker_token: SecretStr | None = Field(
        default=None, description="Attacker (red team) token: offensive laboratory only."
    )
    defender_token: SecretStr | None = Field(
        default=None, description="Defender (blue team) token: registration, verification and its reports only."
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

    @model_validator(mode="after")
    def _distinct_role_tokens(self) -> Settings:
        # Note: SecretStr("") is falsy, so test for None explicitly or empty tokens would slip through.
        tokens = [
            t.get_secret_value() for t in (self.api_token, self.attacker_token, self.defender_token) if t is not None
        ]
        if any(not t for t in tokens):
            raise ValueError("Role tokens must not be empty strings; leave them unset instead.")
        if len(set(tokens)) != len(tokens):
            raise ValueError("Admin, attacker and defender tokens must all be different.")
        return self

    def role_tokens(self) -> list[tuple[str, str]]:
        """(role, token) pairs for every configured role."""
        pairs = (("admin", self.api_token), ("attacker", self.attacker_token), ("defender", self.defender_token))
        return [(role, secret.get_secret_value()) for role, secret in pairs if secret is not None]

    @property
    def auth_enabled(self) -> bool:
        return bool(self.role_tokens())


@lru_cache
def get_settings() -> Settings:
    return Settings()
