"""Reporting endpoints: dashboard summary, per-record reports (JSON or printable HTML), CSV exports."""

from __future__ import annotations

import uuid
from typing import Annotated, Any, Literal

from fastapi import APIRouter, HTTPException, Query, Response
from fastapi.responses import JSONResponse

from app.api.deps import FULL_ACCESS, AnyRole, AttackerAccess, DbDep, DefenderAccess, Role, ServicesDep
from app.models import AttackExperiment, Image, VerificationRecord
from app.schemas.image import ErrorResponse
from app.services import report_html, reports
from app.services.verification import VerificationService, VerificationSettings

router = APIRouter(prefix="/api/reports", tags=["Reports"])

ReportFormat = Literal["json", "html"]


def _html(content: str, filename: str, download: bool) -> Response:
    disposition = "attachment" if download else "inline"
    return Response(
        content=content,
        media_type="text/html; charset=utf-8",
        headers={
            "Content-Security-Policy": report_html.CSP,
            "Content-Disposition": f'{disposition}; filename="{filename}"',
        },
    )


def _json(content: dict[str, Any], filename: str, download: bool) -> Response:
    headers = {"Content-Disposition": f'attachment; filename="{filename}"'} if download else None
    return JSONResponse(content=content, headers=headers)


@router.get(
    "/summary",
    summary="Dashboard statistics and recent activity",
    description="Attackers receive only offensive figures and activity, defenders only defensive ones; admin and "
    "local-lab mode receive both. Sections not visible to the caller are null.",
)
def get_summary(
    db: DbDep,
    role: Annotated[Role, AnyRole],
    scope: Annotated[
        Literal["all", "attacks", "defense"],
        Query(description="Narrow the summary to one side (each workspace asks only for its own). Never widens "
              "what the role may see."),
    ] = "all",
) -> dict[str, Any]:
    full = role in FULL_ACCESS
    include_attacks = (full or role is Role.ATTACKER) and scope in ("all", "attacks")
    include_defense = (full or role is Role.DEFENDER) and scope in ("all", "defense")
    if not (include_attacks or include_defense):
        raise HTTPException(status_code=403, detail=f"The {role.value} role cannot see the requested scope.")
    return reports.summary(db, include_attacks=include_attacks, include_defense=include_defense)


@router.get(
    "/experiments/{experiment_id}",
    dependencies=[AttackerAccess],
    responses={404: {"model": ErrorResponse}, 200: {"content": {"application/json": {}, "text/html": {}}}},
    summary="Report for one attack experiment",
    description="`format=json` (default) or `format=html` (printable, self-contained). `download=true` sets an "
    "attachment disposition.",
)
def experiment_report(
    services: ServicesDep, db: DbDep, experiment_id: uuid.UUID, format: ReportFormat = "json", download: bool = False
) -> Response:
    report = reports.experiment_report(db, str(experiment_id))
    name = f"experiment-{experiment_id}"
    if format == "json":
        return _json(report, f"{name}.json", download)
    exp = db.get(AttackExperiment, str(experiment_id))
    image = db.get(Image, exp.original_image_id) if exp else None
    output_ok = bool(exp and exp.output_version and exp.output_version.is_decodable)
    previews = {
        "original": reports.thumbnail_data_uri(reports.read_stored(services.storage, image.file_path if image else None)),
        "output": reports.thumbnail_data_uri(
            reports.read_stored(services.storage, exp.output_version.file_path) if output_ok else None
        ),
    }
    return _html(report_html.render_experiment(report, previews), f"{name}.html", download)


@router.get(
    "/verification/{verification_id}",
    dependencies=[DefenderAccess],
    responses={404: {"model": ErrorResponse}, 200: {"content": {"application/json": {}, "text/html": {}}}},
    summary="Report for one verification, with evidence",
    description="`format=json` (default) or `format=html` (printable, self-contained, with embedded previews "
    "and difference image). `download=true` sets an attachment disposition.",
)
def verification_report(
    services: ServicesDep, db: DbDep, verification_id: uuid.UUID, format: ReportFormat = "json", download: bool = False
) -> Response:
    report = reports.verification_report(db, str(verification_id))
    name = f"verification-{verification_id}"
    if format == "json":
        return _json(report, f"{name}.json", download)
    record = db.get(VerificationRecord, str(verification_id))
    image = db.get(Image, record.reference_image_id) if record and record.reference_image_id else None
    submitted_valid = bool(((record.verification_details or {}).get("submitted") or {}).get("valid")) if record else False
    service = VerificationService(
        session=db, storage=services.storage, signer=services.signer,
        settings=VerificationSettings(max_upload_bytes=services.settings.max_upload_bytes,
                                      max_pixels=services.settings.max_image_pixels,
                                      decode_limits=services.decode_limits),
    )
    difference = service.difference_png(record) if record else None
    previews = {
        "reference": reports.thumbnail_data_uri(reports.read_stored(services.storage, image.file_path if image else None)),
        "submission": reports.thumbnail_data_uri(
            reports.read_stored(services.storage, record.submitted_file_path) if submitted_valid else None
        ),
        "difference": reports.thumbnail_data_uri(difference),
    }
    return _html(report_html.render_verification(report, previews), f"{name}.html", download)


@router.get("/export/experiments.csv", summary="Export all attack experiments as CSV", dependencies=[AttackerAccess])
def export_experiments(db: DbDep) -> Response:
    return Response(
        content=reports.experiments_csv(db),
        media_type="text/csv; charset=utf-8",
        headers={"Content-Disposition": 'attachment; filename="experiments.csv"'},
    )


@router.get(
    "/export/verifications.csv", summary="Export all verification records as CSV", dependencies=[DefenderAccess]
)
def export_verifications(db: DbDep) -> Response:
    return Response(
        content=reports.verifications_csv(db),
        media_type="text/csv; charset=utf-8",
        headers={"Content-Disposition": 'attachment; filename="verifications.csv"'},
    )
