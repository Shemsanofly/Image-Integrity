"""Offensive module endpoints (attack simulation laboratory)."""

from __future__ import annotations

import uuid
from enum import StrEnum
from typing import Annotated

from fastapi import APIRouter, Query, status
from fastapi.responses import FileResponse
from sqlalchemy import func, select
from sqlalchemy.orm import selectinload

from app.api.deps import DbDep, ServicesDep, WriteAccess
from app.core.errors import NotFoundError
from app.core.image_validation import SUPPORTED_FORMATS
from app.models import AttackExperiment, ExecutionStatus
from app.offensive import CATEGORIES, OPERATIONS
from app.offensive.exiftool import find_exiftool
from app.schemas.attack import (
    AttackCatalogOut,
    AttackRequest,
    CategoryOut,
    ExperimentListOut,
    ExperimentOut,
    ExperimentOutputOut,
    OperationOut,
)
from app.schemas.image import ErrorResponse
from app.services.attacks import AttackService, AttackSettings

router = APIRouter(prefix="/api/attacks", tags=["Offensive module"])

AttackCategory = StrEnum("AttackCategory", {c: c for c in CATEGORIES})  # type: ignore[misc]
StatusFilter = StrEnum("StatusFilter", {s.value: s.value for s in ExecutionStatus})  # type: ignore[misc]


def experiment_out(exp: AttackExperiment) -> ExperimentOut:
    version = exp.output_version
    return ExperimentOut(
        id=exp.id,
        original_image_id=exp.original_image_id,
        replacement_image_id=exp.replacement_image_id,
        attack_type=exp.attack_type,
        operation=exp.operation,
        parameters=exp.parameters,
        original_sha256=exp.original_sha256,
        modified_sha256=exp.modified_sha256,
        hash_changed=None if exp.modified_sha256 is None else exp.modified_sha256 != exp.original_sha256,
        execution_status=exp.execution_status,
        error_message=exp.error_message,
        result_details=exp.result_details or {},
        created_at=exp.created_at,
        output=(
            ExperimentOutputOut(
                version_id=version.id,
                sha256=version.sha256,
                file_size=version.file_size,
                image_format=version.image_format,
                is_decodable=version.is_decodable,
                download_url=f"/api/attacks/experiments/{exp.id}/output",
            )
            if version is not None
            else None
        ),
    )


@router.get("", response_model=AttackCatalogOut, summary="List attack categories, operations and parameters")
def catalog() -> AttackCatalogOut:
    categories = []
    for slug, title in CATEGORIES.items():
        ops = [op for (cat, _), op in OPERATIONS.items() if cat == slug]
        categories.append(
            CategoryOut(
                category=slug,
                title=title,
                endpoint=f"/api/attacks/{slug}",
                operations=[
                    OperationOut(
                        name=op.name,
                        title=op.title,
                        description=op.description,
                        reencodes_pixels=op.reencodes_pixels,
                        parameters_schema=op.params_model.model_json_schema(),
                    )
                    for op in ops
                ],
            )
        )
    return AttackCatalogOut(
        categories=categories,
        exiftool_available=find_exiftool() is not None,
        notes=[
            "Attacks always operate on a copy; the registered original is never modified.",
            "Each attack is recorded as an experiment; its output is stored as a new image version.",
            "Metadata edits on JPEG and PNG are lossless (pixel data copied byte-for-byte); WebP and TIFF "
            "need ExifTool; GIF and BMP have no EXIF container.",
        ],
    )


@router.get("/experiments", response_model=ExperimentListOut, summary="List attack experiments")
def list_experiments(
    db: DbDep,
    image_id: uuid.UUID | None = None,
    attack_type: AttackCategory | None = None,  # type: ignore[valid-type]
    execution_status: StatusFilter | None = None,  # type: ignore[valid-type]
    limit: Annotated[int, Query(ge=1, le=200)] = 50,
    offset: Annotated[int, Query(ge=0)] = 0,
) -> ExperimentListOut:
    filters = []
    if image_id is not None:
        filters.append(AttackExperiment.original_image_id == str(image_id))
    if attack_type is not None:
        filters.append(AttackExperiment.attack_type == attack_type.value)
    if execution_status is not None:
        filters.append(AttackExperiment.execution_status == execution_status.value)
    total = db.scalar(select(func.count()).select_from(AttackExperiment).where(*filters)) or 0
    rows = db.scalars(
        select(AttackExperiment)
        .where(*filters)
        .options(selectinload(AttackExperiment.output_version))
        .order_by(AttackExperiment.created_at.desc(), AttackExperiment.id)
        .limit(limit)
        .offset(offset)
    ).all()
    return ExperimentListOut(items=[experiment_out(r) for r in rows], total=total, limit=limit, offset=offset)


def _get_experiment(db: DbDep, experiment_id: uuid.UUID) -> AttackExperiment:
    exp = db.get(AttackExperiment, str(experiment_id))
    if exp is None:
        raise NotFoundError("Experiment not found.")
    return exp


@router.get(
    "/experiments/{experiment_id}", response_model=ExperimentOut, responses={404: {"model": ErrorResponse}}
)
def get_experiment(db: DbDep, experiment_id: uuid.UUID) -> ExperimentOut:
    return experiment_out(_get_experiment(db, experiment_id))


@router.get(
    "/experiments/{experiment_id}/output",
    response_class=FileResponse,
    responses={404: {"model": ErrorResponse}},
    summary="Download the file produced by an experiment",
    description="Decodable outputs are served inline with their image type; undecodable (corrupted) outputs "
    "are served as an application/octet-stream attachment so browsers never try to render them.",
)
def get_experiment_output(services: ServicesDep, db: DbDep, experiment_id: uuid.UUID) -> FileResponse:
    exp = _get_experiment(db, experiment_id)
    version = exp.output_version
    if version is None:
        raise NotFoundError("This experiment produced no output file.")
    path = services.storage.resolve(version.file_path)
    if not path.is_file():
        raise NotFoundError("Output file is missing from storage.")
    extension = version.filename.rsplit(".", 1)[-1]
    if version.is_decodable and version.image_format:
        media_type, disposition = SUPPORTED_FORMATS[version.image_format].mime_type, "inline"
    else:
        media_type, disposition = "application/octet-stream", "attachment"
    return FileResponse(
        path,
        media_type=media_type,
        filename=f"experiment-{exp.id}.{extension}",
        content_disposition_type=disposition,
        headers={"Cache-Control": "private, max-age=3600, immutable"},
    )


@router.post(
    "/{category}",
    response_model=ExperimentOut,
    status_code=status.HTTP_201_CREATED,
    dependencies=[WriteAccess],
    responses={404: {"model": ErrorResponse}, 422: {"model": ErrorResponse}},
    summary="Run an attack operation on a copy of a registered image",
    description=(
        "Categories: pixel, transform, replace, metadata, compression, binary. Invalid operation names or "
        "parameters return 422 and record nothing. An attack that cannot be applied to this particular image "
        "is recorded with execution_status FAILED. Outputs that no longer decode are recorded as "
        "CORRUPTED_OUTPUT."
    ),
)
def run_attack(
    services: ServicesDep,
    db: DbDep,
    category: AttackCategory,  # type: ignore[valid-type]
    request: AttackRequest,
) -> ExperimentOut:
    settings = services.settings
    service = AttackService(
        session=db,
        storage=services.storage,
        settings=AttackSettings(
            max_pixels=settings.max_image_pixels,
            max_output_bytes=settings.max_attack_output_bytes,
            decode_limits=services.decode_limits,
        ),
    )
    experiment = service.run(category.value, request.image_id, request.operation, request.parameters)
    db.refresh(experiment)
    return experiment_out(experiment)
