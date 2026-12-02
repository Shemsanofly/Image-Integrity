from __future__ import annotations

from datetime import datetime

from pydantic import BaseModel, ConfigDict, Field


class TrustedReferenceOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    sha256: str
    canonical_record: str = Field(description="Exact canonical JSON string that was signed (UTF-8).")
    digital_signature: str = Field(description="Base64-encoded Ed25519 signature over canonical_record.")
    signing_key_id: str
    signature_algorithm: str = "Ed25519"
    created_at: datetime


class ImageOut(BaseModel):
    """Public view of a registered image. Internal storage paths are deliberately not exposed."""

    model_config = ConfigDict(from_attributes=True)

    id: str
    original_filename: str
    sha256: str
    file_size: int
    mime_type: str
    image_format: str
    width: int
    height: int
    registered_at: datetime


class ImageDetailOut(ImageOut):
    trusted_reference: TrustedReferenceOut | None
    version_count: int | None = Field(description="Number of attack versions; null for the defender role.")


class ImageRegistrationOut(BaseModel):
    image: ImageOut
    trusted_reference: TrustedReferenceOut
    declared_content_type: str | None = Field(
        default=None, description="Content type claimed by the client (not trusted; informational)."
    )
    extension_matches_content: bool = Field(
        description="Whether the uploaded file name's extension agrees with the detected format."
    )


class ImageListOut(BaseModel):
    items: list[ImageOut]
    total: int
    limit: int
    offset: int


class ImageVersionOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    original_image_id: str
    experiment_id: str | None
    sha256: str
    file_size: int
    image_format: str | None
    is_decodable: bool
    created_at: datetime
    attack_type: str | None = None
    operation: str | None = None
    execution_status: str | None = None
    content_url: str | None = None


class PublicKeyOut(BaseModel):
    algorithm: str
    key_id: str
    public_key_pem: str


class HealthOut(BaseModel):
    status: str
    app_name: str
    signing_key_id: str
    auth_enabled: bool
    exiftool_available: bool


class WhoAmIOut(BaseModel):
    auth_enabled: bool
    authenticated: bool
    role: str | None = Field(description="admin, attacker, defender, lab (no authentication configured) or null")
    attacker_workspace: bool
    defender_workspace: bool
    overview: bool = Field(description="Instructor overview with both sides' records")
    roles_enforced: bool = Field(description="False in local-lab mode: workspaces are separated only in the UI")


class SystemInfoOut(BaseModel):
    app_name: str
    api_version: str
    schema_version: int
    environment: str
    auth_enabled: bool
    signing_algorithm: str
    signing_key_id: str
    hash_algorithm: str
    supported_formats: list[str]
    max_upload_bytes: int
    max_image_pixels: int
    max_attack_output_bytes: int
    decode_timeout_seconds: float
    decode_memory_limit_mb: int
    exiftool_available: bool


class ErrorBody(BaseModel):
    code: str
    message: str
    details: dict = Field(default_factory=dict)


class ErrorResponse(BaseModel):
    error: ErrorBody
