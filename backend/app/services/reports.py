"""Reporting: dashboard summary, per-experiment and per-verification reports, CSV exports.

Reports are generated on demand from the database and stored files, so they always reflect the current
records. Nothing here changes data.
"""

from __future__ import annotations

import base64
import csv
import io
import json
from typing import Any

from PIL import Image as PILImage
from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session

from app.core.errors import NotFoundError
from app.core.image_validation import SUPPORTED_FORMATS
from app.core.storage import StorageService
from app.models import (
    AttackExperiment,
    AuditLog,
    Classification,
    ExecutionStatus,
    Image,
    ImageVersion,
    SignatureStatus,
    VerificationRecord,
)
from app.models._common import utcnow
from app.offensive import CATEGORIES
from app.schemas.attack import experiment_out
from app.schemas.image import ImageOut
from app.schemas.integrity import verification_out

REPORT_NOTES = [
    "Integrity classification is based solely on SHA-256 comparison with a digitally signed reference.",
    "AUTHENTIC means byte-for-byte identical to the registered file; it does not mean safe or truthful.",
    "Visual, metadata and perceptual comparisons are supplementary evidence and never override the hash.",
    "This system is not a malware scanner.",
]


def _counts(db: Session, column, keys: list[str]) -> dict[str, int]:
    rows = dict(db.execute(select(column, func.count()).group_by(column)).all())
    return {k: int(rows.get(k, 0)) for k in keys}


ATTACK_EVENTS = ("ATTACK_", "ORIGINAL_INTEGRITY_FAILURE")
DEFENSE_EVENTS = ("IMAGE_REGISTERED", "IMAGE_REGISTRATION_REJECTED", "VERIFICATION_", "REFERENCE_")


def summary(
    db: Session, *, include_attacks: bool = True, include_defense: bool = True, activity_limit: int = 15
) -> dict[str, Any]:
    """Dashboard statistics. Each side sees only its own figures and activity (role separation)."""
    by_category: dict[str, dict[str, int]] = {
        c: {s.value: 0 for s in ExecutionStatus} for c in CATEGORIES
    }
    for category, status, count in db.execute(
        select(AttackExperiment.attack_type, AttackExperiment.execution_status, func.count()).group_by(
            AttackExperiment.attack_type, AttackExperiment.execution_status
        )
    ).all():
        by_category.setdefault(category, {s.value: 0 for s in ExecutionStatus})[status] = int(count)

    prefixes = (ATTACK_EVENTS if include_attacks else ()) + (DEFENSE_EVENTS if include_defense else ())
    activity_query = select(AuditLog).order_by(AuditLog.created_at.desc(), AuditLog.id.desc())
    if not (include_attacks and include_defense):
        activity_query = activity_query.where(or_(*[AuditLog.event_type.startswith(p) for p in prefixes]))
    activity = db.scalars(activity_query.limit(activity_limit))
    result = {
        "generated_at": utcnow().isoformat(),
        "scope": {"attacks": include_attacks, "defense": include_defense},
        "totals": {
            "registered_images": db.scalar(select(func.count()).select_from(Image)) or 0,
            "image_versions": db.scalar(select(func.count()).select_from(ImageVersion)) or 0,
            "attack_experiments": db.scalar(select(func.count()).select_from(AttackExperiment)) or 0,
            "verification_attempts": db.scalar(select(func.count()).select_from(VerificationRecord)) or 0,
        },
        "verification_classifications": _counts(
            db, VerificationRecord.classification, [c.value for c in Classification]
        ),
        "signature_statuses": _counts(db, VerificationRecord.signature_status, [s.value for s in SignatureStatus]),
        "experiment_statuses": _counts(db, AttackExperiment.execution_status, [s.value for s in ExecutionStatus]),
        "attack_categories": [
            {
                "category": category,
                "title": CATEGORIES.get(category, category),
                "total": sum(counts.values()),
                "success": counts.get("SUCCESS", 0),
                "corrupted_output": counts.get("CORRUPTED_OUTPUT", 0),
                "failed": counts.get("FAILED", 0),
            }
            for category, counts in by_category.items()
        ],
        "recent_activity": [
            {
                "id": a.id,
                "event_type": a.event_type,
                "entity_id": a.entity_id,
                "description": a.description,
                "created_at": a.created_at.isoformat(),
            }
            for a in activity
        ],
        "notes": REPORT_NOTES,
    }
    if not include_attacks:
        result["totals"]["image_versions"] = None
        result["totals"]["attack_experiments"] = None
        result["experiment_statuses"] = None
        result["attack_categories"] = None
    if not include_defense:
        result["totals"]["verification_attempts"] = None
        result["verification_classifications"] = None
        result["signature_statuses"] = None
    return result


def _image_summary(db: Session, image_id: str | None) -> dict[str, Any] | None:
    if not image_id:
        return None
    image = db.get(Image, image_id)
    return ImageOut.model_validate(image).model_dump(mode="json") if image else None


def experiment_report(db: Session, experiment_id: str) -> dict[str, Any]:
    exp = db.get(AttackExperiment, experiment_id)
    if exp is None:
        raise NotFoundError("Experiment not found.")
    verifications = []
    if exp.modified_sha256:
        rows = db.scalars(
            select(VerificationRecord)
            .where(VerificationRecord.submitted_sha256 == exp.modified_sha256)
            .order_by(VerificationRecord.verified_at.desc())
        ).all()
        verifications = [verification_out(r).model_dump(mode="json") for r in rows]
    return {
        "report_type": "attack_experiment",
        "generated_at": utcnow().isoformat(),
        "experiment": experiment_out(exp).model_dump(mode="json"),
        "original_image": _image_summary(db, exp.original_image_id),
        "replacement_image": _image_summary(db, exp.replacement_image_id),
        "verifications_of_output": verifications,
        "notes": REPORT_NOTES,
    }


def verification_report(db: Session, verification_id: str) -> dict[str, Any]:
    record = db.get(VerificationRecord, verification_id)
    if record is None:
        raise NotFoundError("Verification record not found.")
    related = []
    if record.submitted_sha256:
        rows = db.scalars(
            select(AttackExperiment).where(AttackExperiment.modified_sha256 == record.submitted_sha256)
        ).all()
        related = [experiment_out(r).model_dump(mode="json") for r in rows]
    return {
        "report_type": "verification",
        "generated_at": utcnow().isoformat(),
        "verification": verification_out(record).model_dump(mode="json"),
        "reference_image": _image_summary(db, record.reference_image_id),
        "related_experiments": related,
        "notes": REPORT_NOTES,
    }


# --- CSV export -------------------------------------------------------------------------------------------------

_FORMULA_PREFIXES = ("=", "+", "-", "@", "\t", "\r")


def csv_safe(value: Any) -> str:
    """Neutralise spreadsheet formula injection: user-controlled text (e.g. file names) must not be
    interpreted as a formula when an exported CSV is opened in Excel or LibreOffice."""
    if value is None:
        return ""
    if isinstance(value, (dict, list)):
        value = json.dumps(value, sort_keys=True)
    text = str(value)
    return "'" + text if text.startswith(_FORMULA_PREFIXES) else text


def _write_csv(header: list[str], rows: list[list[Any]]) -> str:
    buf = io.StringIO()
    writer = csv.writer(buf, lineterminator="\n")
    writer.writerow(header)
    for row in rows:
        writer.writerow([csv_safe(v) for v in row])
    return buf.getvalue()


def experiments_csv(db: Session) -> str:
    rows = db.scalars(select(AttackExperiment).order_by(AttackExperiment.created_at)).all()
    return _write_csv(
        ["experiment_id", "created_at", "original_image_id", "replacement_image_id", "attack_type", "operation",
         "execution_status", "original_sha256", "modified_sha256", "hash_changed", "output_decodable",
         "duration_ms", "error_message", "parameters"],
        [
            [e.id, e.created_at.isoformat(), e.original_image_id, e.replacement_image_id, e.attack_type,
             e.operation, e.execution_status, e.original_sha256, e.modified_sha256,
             None if e.modified_sha256 is None else e.modified_sha256 != e.original_sha256,
             (e.result_details or {}).get("output_decodable"), (e.result_details or {}).get("duration_ms"),
             e.error_message, e.parameters]
            for e in rows
        ],
    )


def verifications_csv(db: Session) -> str:
    rows = db.scalars(select(VerificationRecord).order_by(VerificationRecord.verified_at)).all()
    out = []
    for r in rows:
        d = r.verification_details or {}
        reference = d.get("reference") or {}
        hash_cmp = d.get("hash_comparison") or {}
        pixels = (d.get("comparison") or {}).get("pixels") or {}
        out.append([
            r.id, r.verified_at.isoformat(), r.submitted_filename, r.submitted_sha256, r.submitted_file_size,
            r.classification, r.signature_status, r.reference_image_id, reference.get("resolution"),
            hash_cmp.get("match"), pixels.get("differing_percent"), r.processing_time_ms,
            (d.get("timing") or {}).get("hash_ms"),
        ])
    return _write_csv(
        ["verification_id", "verified_at", "submitted_filename", "submitted_sha256", "submitted_file_size",
         "classification", "signature_status", "reference_image_id", "reference_resolution", "hash_match",
         "differing_pixels_percent", "processing_time_ms", "hash_ms"],
        out,
    )


# --- thumbnails for self-contained HTML reports -----------------------------------------------------------------


def thumbnail_data_uri(data: bytes | None, max_side: int = 360) -> str | None:
    """Small PNG preview as a data: URI. Only for files that already passed the isolated decoder."""
    if not data:
        return None
    try:
        with PILImage.open(io.BytesIO(data), formats=list(SUPPORTED_FORMATS)) as img:
            if img.width * img.height > 50_000_000:
                return None
            img.load()
            img.thumbnail((max_side, max_side))
            buf = io.BytesIO()
            img.convert("RGBA").save(buf, "PNG")
    except Exception:  # noqa: BLE001 - a preview is optional
        return None
    return "data:image/png;base64," + base64.b64encode(buf.getvalue()).decode("ascii")


def read_stored(storage: StorageService, relative_path: str | None) -> bytes | None:
    if not relative_path:
        return None
    try:
        path = storage.resolve(relative_path)
    except Exception:  # noqa: BLE001
        return None
    return path.read_bytes() if path.is_file() else None
