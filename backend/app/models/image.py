from __future__ import annotations

from datetime import datetime
from typing import TYPE_CHECKING

from sqlalchemy import Boolean, CheckConstraint, ForeignKey, Integer, String, Text
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.database.session import Base
from app.models._common import SHA256_STR, UUID_STR, UTCDateTime, new_uuid, utcnow

if TYPE_CHECKING:
    from app.models.experiment import AttackExperiment


class Image(Base):
    """A registered (trusted) original image. The file itself lives in storage/originals/."""

    __tablename__ = "images"
    __table_args__ = (
        CheckConstraint("length(sha256) = 64", name="ck_images_sha256_len"),
        CheckConstraint("file_size >= 0", name="ck_images_file_size"),
        CheckConstraint("width > 0 AND height > 0", name="ck_images_dimensions"),
    )

    id: Mapped[str] = mapped_column(UUID_STR, primary_key=True, default=new_uuid)
    original_filename: Mapped[str] = mapped_column(String(255), nullable=False)
    stored_filename: Mapped[str] = mapped_column(String(64), nullable=False, unique=True)
    file_path: Mapped[str] = mapped_column(String(255), nullable=False, unique=True)  # relative to storage root
    sha256: Mapped[str] = mapped_column(SHA256_STR, nullable=False, unique=True, index=True)
    file_size: Mapped[int] = mapped_column(Integer, nullable=False)
    mime_type: Mapped[str] = mapped_column(String(64), nullable=False)
    image_format: Mapped[str] = mapped_column(String(16), nullable=False)
    width: Mapped[int] = mapped_column(Integer, nullable=False)
    height: Mapped[int] = mapped_column(Integer, nullable=False)
    registered_at: Mapped[datetime] = mapped_column(UTCDateTime, nullable=False, default=utcnow, index=True)
    # 64-bit dHash (hex). A similarity *hint* only: it is not part of the signed record and never affects
    # an integrity classification.
    perceptual_hash: Mapped[str | None] = mapped_column(String(16), nullable=True)

    trusted_reference: Mapped[TrustedReference | None] = relationship(
        back_populates="image", uselist=False, cascade="all, delete-orphan"
    )
    versions: Mapped[list[ImageVersion]] = relationship(
        back_populates="original_image",
        order_by="ImageVersion.created_at",
        foreign_keys="ImageVersion.original_image_id",
    )


class TrustedReference(Base):
    """Signed canonical record that anchors trust in an image's SHA-256 fingerprint."""

    __tablename__ = "trusted_references"
    __table_args__ = (CheckConstraint("length(sha256) = 64", name="ck_trusted_references_sha256_len"),)

    id: Mapped[str] = mapped_column(UUID_STR, primary_key=True, default=new_uuid)
    image_id: Mapped[str] = mapped_column(
        UUID_STR, ForeignKey("images.id", ondelete="RESTRICT"), nullable=False, unique=True, index=True
    )
    sha256: Mapped[str] = mapped_column(SHA256_STR, nullable=False, index=True)
    canonical_record: Mapped[str] = mapped_column(Text, nullable=False)  # exact signed UTF-8 JSON string
    digital_signature: Mapped[str] = mapped_column(String(128), nullable=False)  # base64 Ed25519 signature
    signing_key_id: Mapped[str] = mapped_column(String(32), nullable=False, index=True)
    created_at: Mapped[datetime] = mapped_column(UTCDateTime, nullable=False, default=utcnow)

    image: Mapped[Image] = relationship(back_populates="trusted_reference")


class ImageVersion(Base):
    """A file derived from an original by an offensive experiment. Stored in storage/versions/."""

    __tablename__ = "image_versions"
    __table_args__ = (CheckConstraint("length(sha256) = 64", name="ck_image_versions_sha256_len"),)

    id: Mapped[str] = mapped_column(UUID_STR, primary_key=True, default=new_uuid)
    original_image_id: Mapped[str] = mapped_column(
        UUID_STR, ForeignKey("images.id", ondelete="RESTRICT"), nullable=False, index=True
    )
    experiment_id: Mapped[str | None] = mapped_column(
        UUID_STR, ForeignKey("attack_experiments.id", ondelete="RESTRICT"), nullable=True, unique=True
    )
    filename: Mapped[str] = mapped_column(String(64), nullable=False, unique=True)
    file_path: Mapped[str] = mapped_column(String(255), nullable=False, unique=True)
    sha256: Mapped[str] = mapped_column(SHA256_STR, nullable=False, index=True)
    file_size: Mapped[int] = mapped_column(Integer, nullable=False)
    image_format: Mapped[str | None] = mapped_column(String(16), nullable=True)  # None if undecodable
    is_decodable: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    created_at: Mapped[datetime] = mapped_column(UTCDateTime, nullable=False, default=utcnow)

    original_image: Mapped[Image] = relationship(back_populates="versions", foreign_keys=[original_image_id])
    experiment: Mapped[AttackExperiment | None] = relationship(back_populates="output_version")
