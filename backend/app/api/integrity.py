"""Defensive module endpoints: verification of submitted images and of trusted references."""

from __future__ import annotations

import uuid
from enum import StrEnum
from typing import Annotated

from fastapi import APIRouter, File, Form, Query, Response, UploadFile, status
from fastapi.responses import FileResponse
from sqlalchemy import func, select

from app.api.deps import AppServices, DbDep, ServicesDep, WriteAccess
from app.core.errors import NotFoundError
from app.core.image_validation import SUPPORTED_FORMATS
from app.models import Classification, VerificationRecord
from app.models._common import utcnow
from app.schemas.image import ErrorResponse
from app.schemas.integrity import ReferenceVerificationOut, VerificationLinks, VerificationListOut, VerificationOut
from app.services.verification import VerificationService, VerificationSettings

router = APIRouter(prefix="/api/integrity", tags=["Defensive module"])

ClassificationFilter = StrEnum("ClassificationFilter", {c.value: c.value for c in Classification})  # type: ignore[misc]


def _service(services: AppServices, db) -> VerificationService:
    return VerificationService(
        session=db,
        storage=services.storage,
        signer=services.signer,
        settings=VerificationSettings(
            max_upload_bytes=services.settings.max_upload_bytes,
            max_pixels=services.settings.max_image_pixels,
            decode_limits=services.decode_limits,
        ),
    )


def verification_out(record: VerificationRecord) -> VerificationOut:
    details = record.verification_details or {}
    comparison = details.get("comparison") or {}
    base = f"/api/integrity/records/{record.id}"
    return VerificationOut(
        id=record.id,
        classification=record.classification,
        explanation=details.get("explanation", ""),
        signature_status=record.signature_status,
        submitted_filename=record.submitted_filename,
        submitted_sha256=record.submitted_sha256,
        submitted_file_size=record.submitted_file_size,
        reference_image_id=record.reference_image_id,
        processing_time_ms=record.processing_time_ms,
        verified_at=record.verified_at,
        details=details,
        links=VerificationLinks(
            submission=f"{base}/submission",
            reference_content=f"/api/images/{record.reference_image_id}/content" if record.reference_image_id else None,
            difference_image=f"{base}/difference" if comparison.get("difference_image_available") else None,
        ),
    )


@router.post(
    "/verify",
    response_model=VerificationOut,
    status_code=status.HTTP_201_CREATED,
    dependencies=[WriteAccess],
    responses={404: {"model": ErrorResponse}, 413: {"model": ErrorResponse}},
    summary="Verify a submitted image against the trusted references",
    description=(
        "Classifies the upload as AUTHENTIC, MODIFIED, UNKNOWN, REFERENCE_UNTRUSTED or INVALID_FILE and stores "
        "a verification record with evidence. Optionally give `reference_image_id` to check the file against "
        "a specific registered image (needed to detect a replacement or modification of a file that was not "
        "produced in this lab). Invalid files are recorded as INVALID_FILE, not rejected."
    ),
)
def verify_image(
    services: ServicesDep,
    db: DbDep,
    file: Annotated[UploadFile, File(description="The image to verify.")],
    reference_image_id: Annotated[uuid.UUID | None, Form(description="Expected registered image (optional).")] = None,
) -> VerificationOut:
    record = _service(services, db).verify(file.file, file.filename, reference_image_id)
    return verification_out(record)


@router.get("/records", response_model=VerificationListOut, summary="List verification records")
def list_records(
    db: DbDep,
    classification: ClassificationFilter | None = None,  # type: ignore[valid-type]
    reference_image_id: uuid.UUID | None = None,
    limit: Annotated[int, Query(ge=1, le=200)] = 50,
    offset: Annotated[int, Query(ge=0)] = 0,
) -> VerificationListOut:
    filters = []
    if classification is not None:
        filters.append(VerificationRecord.classification == classification.value)
    if reference_image_id is not None:
        filters.append(VerificationRecord.reference_image_id == str(reference_image_id))
    total = db.scalar(select(func.count()).select_from(VerificationRecord).where(*filters)) or 0
    rows = db.scalars(
        select(VerificationRecord)
        .where(*filters)
        .order_by(VerificationRecord.verified_at.desc(), VerificationRecord.id)
        .limit(limit)
        .offset(offset)
    ).all()
    return VerificationListOut(items=[verification_out(r) for r in rows], total=total, limit=limit, offset=offset)


def _get_record(db: DbDep, verification_id: uuid.UUID) -> VerificationRecord:
    record = db.get(VerificationRecord, str(verification_id))
    if record is None:
        raise NotFoundError("Verification record not found.")
    return record


@router.get(
    "/records/{verification_id}", response_model=VerificationOut, responses={404: {"model": ErrorResponse}}
)
def get_record(db: DbDep, verification_id: uuid.UUID) -> VerificationOut:
    return verification_out(_get_record(db, verification_id))


@router.get(
    "/records/{verification_id}/submission",
    response_class=FileResponse,
    responses={404: {"model": ErrorResponse}},
    summary="The submitted file, as received",
    description="Valid images are served inline; invalid files only as an application/octet-stream attachment.",
)
def get_submission(services: ServicesDep, db: DbDep, verification_id: uuid.UUID) -> FileResponse:
    record = _get_record(db, verification_id)
    if not record.submitted_file_path:
        raise NotFoundError("No stored submission for this record.")
    path = services.storage.resolve(record.submitted_file_path)
    if not path.is_file():
        raise NotFoundError("Stored submission is missing.")
    submitted = (record.verification_details or {}).get("submitted") or {}
    fmt = submitted.get("format")
    if submitted.get("valid") and fmt in SUPPORTED_FORMATS:
        media_type, disposition = SUPPORTED_FORMATS[fmt].mime_type, "inline"
    else:
        media_type, disposition = "application/octet-stream", "attachment"
    return FileResponse(
        path,
        media_type=media_type,
        filename=f"submission-{record.id}.{path.suffix.lstrip('.')}",
        content_disposition_type=disposition,
        headers={"Cache-Control": "private, max-age=3600, immutable"},
    )


@router.get(
    "/records/{verification_id}/difference",
    responses={200: {"content": {"image/png": {}}}, 404: {"model": ErrorResponse}},
    response_class=Response,
    summary="Difference image (supplementary evidence)",
    description="Greyscale reference with differing pixels in red. Available only when both images decode and "
    "have the same dimensions. Supplementary: it never changes the classification.",
)
def get_difference(services: ServicesDep, db: DbDep, verification_id: uuid.UUID) -> Response:
    record = _get_record(db, verification_id)
    png = _service(services, db).difference_png(record)
    if png is None:
        raise NotFoundError("No difference image is available for this verification.")
    return Response(content=png, media_type="image/png", headers={"Cache-Control": "private, max-age=3600"})


@router.post(
    "/verify-reference/{image_id}",
    response_model=ReferenceVerificationOut,
    dependencies=[WriteAccess],
    responses={404: {"model": ErrorResponse}},
    summary="Verify the trusted reference record of a registered image",
    description="Checks the Ed25519 signature, the signing key, canonical form and consistency between the "
    "signed record and the database. Also reports whether the stored original still matches its fingerprint.",
)
def verify_reference(services: ServicesDep, db: DbDep, image_id: uuid.UUID) -> ReferenceVerificationOut:
    check = _service(services, db).check_reference_by_id(image_id)
    return ReferenceVerificationOut(
        image_id=check.image_id,
        trusted=check.trusted,
        signature_status=check.status.value,
        reasons=check.reasons,
        signing_key_id=check.signing_key_id,
        trusted_key_id=services.signer.key_id,
        signed_record=check.signed_record,
        stored_original_intact=check.stored_original_intact,
        checked_at=utcnow(),
    )
