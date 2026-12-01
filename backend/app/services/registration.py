"""Image registration use case (defensive module, §7.1 of the specification).

Steps:
 1. Stream the upload into the temporary area, enforcing the size limit and computing SHA-256.
 2. Identify the real format from magic bytes and decode it in an isolated, resource-limited process.
 3. Reject duplicates (identical SHA-256 already registered).
 4. Copy the file into storage/originals under a random name, make it read-only, and re-hash it.
 5. In one database transaction: insert the image, its Ed25519-signed trusted reference, and an audit entry.
 6. On any failure after the file was stored, remove the stored file so no orphan remains.
"""

from __future__ import annotations

import logging
from dataclasses import dataclass
from typing import BinaryIO

from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.errors import AppError, DuplicateImageError, StorageError
from app.core.filenames import extension_matches, sanitize_client_filename
from app.core.hashing import digests_equal, sha256_file
from app.core.image_validation import DecodeLimits, validate_image_file
from app.core.storage import StorageArea, StorageService, StoredFile
from app.defensive.reference import build_reference_payload, sign_reference
from app.defensive.signing import ReferenceSigner
from app.models import Image, TrustedReference
from app.models._common import new_uuid, utcnow
from app.services.audit import AuditEvent, record_event

logger = logging.getLogger(__name__)


@dataclass(frozen=True)
class RegistrationResult:
    image: Image
    reference: TrustedReference
    extension_matches_content: bool


class RegistrationService:
    def __init__(
        self,
        *,
        session: Session,
        storage: StorageService,
        signer: ReferenceSigner,
        max_upload_bytes: int,
        decode_limits: DecodeLimits,
    ) -> None:
        self.session = session
        self.storage = storage
        self.signer = signer
        self.max_upload_bytes = max_upload_bytes
        self.decode_limits = decode_limits

    def register(self, stream: BinaryIO, client_filename: str | None) -> RegistrationResult:
        original_filename = sanitize_client_filename(client_filename)
        staged = self.storage.stage_upload(stream, self.max_upload_bytes)
        stored: StoredFile | None = None
        try:
            try:
                info = validate_image_file(staged.path, staged.head, self.decode_limits)
            except AppError as exc:
                self._audit_rejection(original_filename, staged.sha256, exc)
                raise

            existing = self.session.scalar(select(Image).where(Image.sha256 == staged.sha256))
            if existing is not None:
                raise DuplicateImageError(
                    "An image with identical content (same SHA-256) is already registered.",
                    details={"existing_image_id": existing.id, "sha256": staged.sha256},
                )

            stored = self.storage.store_copy(
                staged.path, StorageArea.ORIGINALS, info.format.extension, read_only=True
            )
            stored_hash = sha256_file(stored.absolute_path)
            if not digests_equal(stored_hash, staged.sha256):
                raise StorageError("Stored file does not match the uploaded content.")

            image_id = new_uuid()
            registered_at = utcnow()
            payload = build_reference_payload(
                image_id=image_id,
                sha256=staged.sha256,
                file_size=staged.size,
                image_format=info.format.name,
                mime_type=info.format.mime_type,
                width=info.width,
                height=info.height,
                original_filename=original_filename,
                registered_at=registered_at,
                signing_key_id=self.signer.key_id,
            )
            signed = sign_reference(self.signer, payload)

            image = Image(
                id=image_id,
                original_filename=original_filename,
                stored_filename=stored.stored_filename,
                file_path=stored.relative_path,
                sha256=staged.sha256,
                file_size=staged.size,
                mime_type=info.format.mime_type,
                image_format=info.format.name,
                width=info.width,
                height=info.height,
                registered_at=registered_at,
                perceptual_hash=info.perceptual_hash,
            )
            reference = TrustedReference(
                image_id=image_id,
                sha256=staged.sha256,
                canonical_record=signed.canonical_record,
                digital_signature=signed.signature.signature_b64,
                signing_key_id=signed.signature.key_id,
                created_at=registered_at,
            )
            self.session.add_all([image, reference])
            record_event(
                self.session,
                AuditEvent.IMAGE_REGISTERED,
                f"Registered image '{original_filename}' with signed trusted reference.",
                entity_id=image_id,
                details={"sha256": staged.sha256, "signing_key_id": self.signer.key_id},
            )
            try:
                self.session.commit()
            except IntegrityError as exc:
                self.session.rollback()
                # Concurrent registration of the same bytes raced past the duplicate check.
                raise DuplicateImageError(
                    "An image with identical content (same SHA-256) is already registered.",
                    details={"sha256": staged.sha256},
                ) from exc
            logger.info("Registered image %s sha256=%s", image_id, staged.sha256)
            return RegistrationResult(
                image=image,
                reference=reference,
                extension_matches_content=extension_matches(original_filename, info.format.extension),
            )
        except BaseException:
            self.session.rollback()
            if stored is not None:
                self.storage.delete(stored)
            raise
        finally:
            staged.path.unlink(missing_ok=True)

    def _audit_rejection(self, filename: str, sha256: str, exc: AppError) -> None:
        try:
            record_event(
                self.session,
                AuditEvent.IMAGE_REGISTRATION_REJECTED,
                f"Rejected registration of '{filename}': {exc.message}",
                details={"sha256": sha256, "code": exc.code, **{k: v for k, v in exc.details.items()}},
            )
            self.session.commit()
        except Exception:  # pragma: no cover - auditing must not mask the original error
            self.session.rollback()
            logger.exception("Failed to write rejection audit event")
