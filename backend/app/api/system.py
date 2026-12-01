"""Health and public-key endpoints."""

from __future__ import annotations

import shutil

from fastapi import APIRouter

from app.api.deps import ServicesDep
from app.defensive.signing import ALGORITHM
from app.core.image_validation import SUPPORTED_FORMATS
from app.database.session import SCHEMA_VERSION
from app.schemas.image import HealthOut, PublicKeyOut, SystemInfoOut

router = APIRouter(prefix="/api", tags=["System"])


@router.get("/health", response_model=HealthOut)
def health(services: ServicesDep) -> HealthOut:
    return HealthOut(
        status="ok",
        app_name=services.settings.app_name,
        signing_key_id=services.signer.key_id,
        auth_enabled=services.settings.auth_enabled,
        exiftool_available=shutil.which("exiftool") is not None,
    )


@router.get(
    "/keys/public",
    response_model=PublicKeyOut,
    summary="Public key used to verify trusted reference signatures",
)
def public_key(services: ServicesDep) -> PublicKeyOut:
    return PublicKeyOut(
        algorithm=ALGORITHM, key_id=services.signer.key_id, public_key_pem=services.signer.public_key_pem
    )


@router.get(
    "/system/info",
    response_model=SystemInfoOut,
    summary="Read-only configuration relevant to users (no secrets, no filesystem paths)",
)
def system_info(services: ServicesDep) -> SystemInfoOut:
    settings = services.settings
    return SystemInfoOut(
        app_name=settings.app_name,
        api_version="0.4.0",
        schema_version=SCHEMA_VERSION,
        environment=settings.environment,
        auth_enabled=settings.auth_enabled,
        signing_algorithm=ALGORITHM,
        signing_key_id=services.signer.key_id,
        hash_algorithm="SHA-256",
        supported_formats=[f.name for f in SUPPORTED_FORMATS.values()],
        max_upload_bytes=settings.max_upload_bytes,
        max_image_pixels=settings.max_image_pixels,
        max_attack_output_bytes=settings.max_attack_output_bytes,
        decode_timeout_seconds=settings.decode_timeout_seconds,
        decode_memory_limit_mb=settings.decode_memory_limit_mb,
        exiftool_available=shutil.which("exiftool") is not None,
    )
