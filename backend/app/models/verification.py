from __future__ import annotations

from datetime import datetime
from enum import StrEnum
from typing import Any

from sqlalchemy import JSON, CheckConstraint, Float, ForeignKey, Integer, String
from sqlalchemy.orm import Mapped, mapped_column

from app.database.session import Base
from app.models._common import SHA256_STR, UUID_STR, UTCDateTime, new_uuid, utcnow


class Classification(StrEnum):
    AUTHENTIC = "AUTHENTIC"
    MODIFIED = "MODIFIED"
    UNKNOWN = "UNKNOWN"
    REFERENCE_UNTRUSTED = "REFERENCE_UNTRUSTED"
    INVALID_FILE = "INVALID_FILE"


class SignatureStatus(StrEnum):
    VALID = "VALID"
    INVALID = "INVALID"
    NOT_CHECKED = "NOT_CHECKED"  # no reference resolved, or file invalid before lookup


class VerificationRecord(Base):
    __tablename__ = "verification_records"
    __table_args__ = (
        CheckConstraint(
            "classification IN ('AUTHENTIC', 'MODIFIED', 'UNKNOWN', 'REFERENCE_UNTRUSTED', 'INVALID_FILE')",
            name="ck_verification_records_classification",
        ),
        CheckConstraint(
            "signature_status IN ('VALID', 'INVALID', 'NOT_CHECKED')", name="ck_verification_records_signature"
        ),
    )

    id: Mapped[str] = mapped_column(UUID_STR, primary_key=True, default=new_uuid)
    submitted_filename: Mapped[str] = mapped_column(String(255), nullable=False)
    submitted_sha256: Mapped[str | None] = mapped_column(SHA256_STR, nullable=True, index=True)
    submitted_file_size: Mapped[int | None] = mapped_column(Integer, nullable=True)
    submitted_file_path: Mapped[str | None] = mapped_column(String(255), nullable=True)  # relative
    reference_image_id: Mapped[str | None] = mapped_column(
        UUID_STR, ForeignKey("images.id", ondelete="RESTRICT"), nullable=True, index=True
    )
    classification: Mapped[str] = mapped_column(String(24), nullable=False, index=True)
    signature_status: Mapped[str] = mapped_column(String(16), nullable=False)
    verification_details: Mapped[dict[str, Any]] = mapped_column(JSON, nullable=False, default=dict)
    processing_time_ms: Mapped[float | None] = mapped_column(Float, nullable=True)
    verified_at: Mapped[datetime] = mapped_column(UTCDateTime, nullable=False, default=utcnow, index=True)
