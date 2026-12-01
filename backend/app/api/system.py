"""Health and public-key endpoints."""

from __future__ import annotations

import shutil

from fastapi import APIRouter

from app.api.deps import ServicesDep
from app.defensive.signing import ALGORITHM
from app.schemas.image import HealthOut, PublicKeyOut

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
