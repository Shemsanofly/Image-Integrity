"""Image registration and browsing endpoints."""

from __future__ import annotations

import uuid
from typing import Annotated

from fastapi import APIRouter, File, Query, UploadFile, status
from fastapi.responses import FileResponse
from sqlalchemy import func, select
from sqlalchemy.orm import selectinload

from app.api.deps import FULL_ACCESS, AnyRole, AttackerAccess, DbDep, DefenderAccess, Role, ServicesDep
from app.core.errors import NotFoundError
from app.core.image_validation import SUPPORTED_FORMATS
from app.models import Image, ImageVersion
from app.schemas.image import (
    ErrorResponse,
    ImageDetailOut,
    ImageListOut,
    ImageOut,
    ImageRegistrationOut,
    ImageVersionOut,
    TrustedReferenceOut,
)
from app.services.registration import RegistrationService

router = APIRouter(prefix="/api/images", tags=["Image registration"])

_ERRORS = {
    404: {"model": ErrorResponse},
    409: {"model": ErrorResponse},
    413: {"model": ErrorResponse},
    415: {"model": ErrorResponse},
    422: {"model": ErrorResponse},
}


def _get_image_or_404(db: DbDep, image_id: uuid.UUID) -> Image:
    image = db.get(Image, str(image_id))
    if image is None:
        raise NotFoundError("Image not found.")
    return image


@router.post(
    "/register",
    response_model=ImageRegistrationOut,
    status_code=status.HTTP_201_CREATED,
    dependencies=[DefenderAccess],
    responses=_ERRORS,
    summary="Register an image as a trusted reference",
    description=(
        "Validates the upload (size, real format from magic bytes, isolated decode), computes its SHA-256 "
        "fingerprint, stores the original under a random name, and creates an Ed25519-signed trusted "
        "reference record. Identical content that is already registered returns 409."
    ),
)
def register_image(
    services: ServicesDep,
    db: DbDep,
    file: Annotated[UploadFile, File(description="Image file (JPEG, PNG, GIF, WebP, BMP or TIFF).")],
) -> ImageRegistrationOut:
    service = RegistrationService(
        session=db,
        storage=services.storage,
        signer=services.signer,
        max_upload_bytes=services.settings.max_upload_bytes,
        decode_limits=services.decode_limits,
    )
    result = service.register(file.file, file.filename)
    return ImageRegistrationOut(
        image=ImageOut.model_validate(result.image),
        trusted_reference=TrustedReferenceOut.model_validate(result.reference),
        declared_content_type=file.content_type,
        extension_matches_content=result.extension_matches_content,
    )


@router.get("", response_model=ImageListOut, summary="List registered images", dependencies=[AnyRole])
def list_images(
    db: DbDep,
    limit: Annotated[int, Query(ge=1, le=200)] = 50,
    offset: Annotated[int, Query(ge=0)] = 0,
) -> ImageListOut:
    total = db.scalar(select(func.count()).select_from(Image)) or 0
    rows = db.scalars(
        select(Image).order_by(Image.registered_at.desc(), Image.id).limit(limit).offset(offset)
    ).all()
    return ImageListOut(items=[ImageOut.model_validate(r) for r in rows], total=total, limit=limit, offset=offset)


@router.get("/{image_id}", response_model=ImageDetailOut, responses={404: {"model": ErrorResponse}})
def get_image(db: DbDep, image_id: uuid.UUID, role: Annotated[Role, AnyRole]) -> ImageDetailOut:
    image = _get_image_or_404(db, image_id)
    # The number of attack versions is offensive information: hidden from the defender role.
    version_count = None
    if role in FULL_ACCESS or role is Role.ATTACKER:
        version_count = db.scalar(
            select(func.count()).select_from(ImageVersion).where(ImageVersion.original_image_id == image.id)
        ) or 0
    return ImageDetailOut(
        **ImageOut.model_validate(image).model_dump(),
        trusted_reference=(
            TrustedReferenceOut.model_validate(image.trusted_reference) if image.trusted_reference else None
        ),
        version_count=version_count,
    )


@router.get(
    "/{image_id}/versions",
    response_model=list[ImageVersionOut],
    responses={404: {"model": ErrorResponse}},
    dependencies=[AttackerAccess],
    summary="List modified versions produced from this image by offensive experiments",
)
def list_image_versions(db: DbDep, image_id: uuid.UUID) -> list[ImageVersionOut]:
    image = _get_image_or_404(db, image_id)
    rows = db.scalars(
        select(ImageVersion)
        .where(ImageVersion.original_image_id == image.id)
        .options(selectinload(ImageVersion.experiment))
        .order_by(ImageVersion.created_at.desc())
    ).all()
    out = []
    for row in rows:
        item = ImageVersionOut.model_validate(row)
        if row.experiment is not None:
            item.attack_type = row.experiment.attack_type
            item.operation = row.experiment.operation
            item.execution_status = row.experiment.execution_status
            item.content_url = f"/api/attacks/experiments/{row.experiment.id}/output"
        out.append(item)
    return out


@router.get(
    "/{image_id}/content",
    response_class=FileResponse,
    responses={404: {"model": ErrorResponse}, 200: {"content": {f.mime_type: {} for f in SUPPORTED_FORMATS.values()}}},
    dependencies=[AnyRole],
    summary="Download the registered original (served through the API, never from a public directory)",
)
def get_image_content(services: ServicesDep, db: DbDep, image_id: uuid.UUID) -> FileResponse:
    image = _get_image_or_404(db, image_id)
    path = services.storage.resolve(image.file_path)
    if not path.is_file():
        raise NotFoundError("Stored file for this image is missing.")
    extension = image.stored_filename.rsplit(".", 1)[-1]
    return FileResponse(
        path,
        media_type=image.mime_type,
        filename=f"{image.id}.{extension}",
        content_disposition_type="inline",
        headers={"Cache-Control": "private, max-age=3600, immutable"},
    )
