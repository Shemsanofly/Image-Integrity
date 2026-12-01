from __future__ import annotations

from datetime import datetime
from enum import StrEnum
from typing import TYPE_CHECKING, Any

from sqlalchemy import JSON, CheckConstraint, ForeignKey, String, Text
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.database.session import Base
from app.models._common import SHA256_STR, UUID_STR, UTCDateTime, new_uuid, utcnow

if TYPE_CHECKING:
    from app.models.image import ImageVersion


class ExecutionStatus(StrEnum):
    SUCCESS = "SUCCESS"  # output produced and decodes as an image
    CORRUPTED_OUTPUT = "CORRUPTED_OUTPUT"  # output produced on purpose but does not decode (binary attacks)
    FAILED = "FAILED"  # operation could not be performed


class AttackExperiment(Base):
    __tablename__ = "attack_experiments"
    __table_args__ = (
        CheckConstraint(
            "execution_status IN ('SUCCESS', 'CORRUPTED_OUTPUT', 'FAILED')", name="ck_attack_experiments_status"
        ),
    )

    id: Mapped[str] = mapped_column(UUID_STR, primary_key=True, default=new_uuid)
    original_image_id: Mapped[str] = mapped_column(
        UUID_STR, ForeignKey("images.id", ondelete="RESTRICT"), nullable=False, index=True
    )
    replacement_image_id: Mapped[str | None] = mapped_column(
        UUID_STR, ForeignKey("images.id", ondelete="RESTRICT"), nullable=True
    )
    attack_type: Mapped[str] = mapped_column(String(32), nullable=False, index=True)
    operation: Mapped[str] = mapped_column(String(64), nullable=False)
    parameters: Mapped[dict[str, Any]] = mapped_column(JSON, nullable=False, default=dict)
    original_sha256: Mapped[str] = mapped_column(SHA256_STR, nullable=False)
    modified_sha256: Mapped[str | None] = mapped_column(SHA256_STR, nullable=True)
    execution_status: Mapped[str] = mapped_column(String(20), nullable=False)
    error_message: Mapped[str | None] = mapped_column(Text, nullable=True)
    # Observed outcome (output dimensions/format, decodability, timing, notes). Parameters hold the inputs.
    result_details: Mapped[dict[str, Any]] = mapped_column(JSON, nullable=False, default=dict)
    created_at: Mapped[datetime] = mapped_column(UTCDateTime, nullable=False, default=utcnow, index=True)

    output_version: Mapped[ImageVersion | None] = relationship(back_populates="experiment", uselist=False)
