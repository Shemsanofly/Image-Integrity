"""Image verification use case (defensive module, specification §7.2-7.4).

 1. Stage the upload (size limit enforced), compute its SHA-256 (timed separately for evaluation).
 2. Validate it: magic bytes + isolated, resource-limited decode. Failure -> INVALID_FILE (still recorded).
 3. Keep a read-only copy in storage/submissions as evidence.
 4. Resolve the trusted reference, in this order:
      a. ``reference_image_id`` chosen by the user                     -> "explicit"
      b. a registered image with exactly this SHA-256                  -> "registered_sha256_match"
      c. a recorded lab-generated version with exactly this SHA-256   -> "lab_version" (its original)
    Nothing found -> UNKNOWN. A file is never MODIFIED just because it is unregistered.
 5. Verify the reference's Ed25519 signature and DB/record consistency -> REFERENCE_UNTRUSTED on failure.
 6. Compare the submitted SHA-256 with the SHA-256 *inside the signed record* -> AUTHENTIC / MODIFIED.
 7. Collect supplementary evidence (format, size, dimensions, metadata diff, pixel statistics, perceptual
    distance, similar registered images). Evidence never changes the classification.
 8. Store the verification record and an audit event in one transaction.
"""

from __future__ import annotations

import logging
import time
import uuid
from dataclasses import dataclass
from typing import Any, BinaryIO

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.errors import InvalidImageError, NotFoundError, StorageError, UnsupportedFormatError
from app.core.filenames import sanitize_client_filename
from app.core.hashing import digests_equal, sha256_file
from app.core.image_validation import DecodedImageInfo, DecodeLimits, decode_isolated, detect_format, validate_image_file
from app.core.storage import StorageArea, StorageService, StoredFile
from app.defensive import comparison
from app.defensive.classification import EXPLANATIONS, classify
from app.defensive.reference_verification import ReferenceCheck, verify_reference
from app.defensive.signing import ReferenceSigner
from app.models import Classification, Image, ImageVersion, SignatureStatus, TrustedReference, VerificationRecord
from app.services.audit import record_event

logger = logging.getLogger(__name__)

SUPPLEMENTARY_NOTE = (
    "Visual, metadata and perceptual comparisons are supplementary evidence. They never override the "
    "SHA-256 integrity result."
)
AUTHENTIC_NOTE = "AUTHENTIC means byte-for-byte identical to the registered file. It does not mean safe or truthful."
LAB_VERSION_NOTE = (
    "The reference was identified because this exact file was produced by a recorded lab experiment. "
    "Outside the lab, select the expected reference image explicitly."
)


class AuditEventType:
    VERIFICATION_PERFORMED = "VERIFICATION_PERFORMED"
    REFERENCE_CHECKED = "REFERENCE_CHECKED"


@dataclass(frozen=True)
class VerificationSettings:
    max_upload_bytes: int
    max_pixels: int
    decode_limits: DecodeLimits


@dataclass
class ResolvedReference:
    image: Image
    method: str
    experiment_ids: list[str] | None = None


class VerificationService:
    def __init__(
        self, *, session: Session, storage: StorageService, signer: ReferenceSigner, settings: VerificationSettings
    ) -> None:
        self.session = session
        self.storage = storage
        self.signer = signer
        self.settings = settings

    # -- reference checks --------------------------------------------------------------------------------------
    def check_reference(self, image: Image) -> ReferenceCheck:
        return verify_reference(
            image, public_key=self.signer.public_key, trusted_key_id=self.signer.key_id, storage=self.storage
        )

    def check_reference_by_id(self, image_id: uuid.UUID) -> ReferenceCheck:
        image = self.session.get(Image, str(image_id))
        if image is None:
            raise NotFoundError("Image not found.")
        check = self.check_reference(image)
        record_event(
            self.session,
            AuditEventType.REFERENCE_CHECKED,
            f"Trusted reference of image {image.id}: {check.status.value}",
            entity_id=image.id,
            details=check.as_dict(),
        )
        self.session.commit()
        return check

    # -- verification ------------------------------------------------------------------------------------------
    def verify(
        self,
        stream: BinaryIO,
        client_filename: str | None,
        reference_image_id: uuid.UUID | None = None,
        *,
        use_lab_records: bool = True,
    ) -> VerificationRecord:
        started = time.perf_counter()
        filename = sanitize_client_filename(client_filename)
        explicit: Image | None = None
        if reference_image_id is not None:
            explicit = self.session.get(Image, str(reference_image_id))
            if explicit is None:
                raise NotFoundError("Selected reference image not found.", details={"image_id": str(reference_image_id)})

        staged = self.storage.stage_upload(stream, self.settings.max_upload_bytes)
        stored: StoredFile | None = None
        try:
            hash_started = time.perf_counter()
            submitted_sha256 = sha256_file(staged.path)
            hash_ms = (time.perf_counter() - hash_started) * 1000
            if not digests_equal(submitted_sha256, staged.sha256):
                raise StorageError("Upload changed while being processed.")

            info: DecodedImageInfo | None = None
            validation_error: dict[str, Any] | None = None
            try:
                info = validate_image_file(staged.path, staged.head, self.settings.decode_limits)
            except (UnsupportedFormatError, InvalidImageError) as exc:
                validation_error = {"code": exc.code, "message": exc.message, **exc.details}

            sniffed = detect_format(staged.head)
            extension = info.format.extension if info else (sniffed.extension if sniffed else "bin")
            stored = self.storage.store_copy(staged.path, StorageArea.SUBMISSIONS, extension, read_only=True)

            resolved = self._resolve_reference(submitted_sha256, explicit, use_lab_records=use_lab_records)
            check = self.check_reference(resolved.image) if resolved else None
            classification = classify(
                file_valid=info is not None,
                reference_found=resolved is not None,
                reference_trusted=bool(check and check.trusted),
                submitted_sha256=submitted_sha256,
                signed_sha256=check.signed_sha256 if check else None,
            )

            details = self._evidence(
                classification=classification,
                filename=filename,
                size=staged.size,
                sha256=submitted_sha256,
                info=info,
                validation_error=validation_error,
                resolved=resolved,
                check=check,
                submission_bytes=stored.absolute_path.read_bytes(),
            )
            details["lab_records_used"] = use_lab_records
            details["timing"] = {
                "hash_ms": round(hash_ms, 3),
                "total_ms": round((time.perf_counter() - started) * 1000, 3),
            }

            record = VerificationRecord(
                submitted_filename=filename,
                submitted_sha256=submitted_sha256,
                submitted_file_size=staged.size,
                submitted_file_path=stored.relative_path,
                reference_image_id=resolved.image.id if resolved else None,
                classification=classification.value,
                signature_status=(check.status if check else SignatureStatus.NOT_CHECKED).value,
                verification_details=details,
                processing_time_ms=details["timing"]["total_ms"],
            )
            self.session.add(record)
            self.session.flush()
            record_event(
                self.session,
                AuditEventType.VERIFICATION_PERFORMED,
                f"Verified '{filename}': {classification.value}",
                entity_id=record.id,
                details={
                    "sha256": submitted_sha256,
                    "reference_image_id": record.reference_image_id,
                    "signature_status": record.signature_status,
                },
            )
            self.session.commit()
            return record
        except BaseException:
            self.session.rollback()
            if stored is not None:
                self.storage.delete(stored)
            raise
        finally:
            staged.path.unlink(missing_ok=True)

    # -- helpers -----------------------------------------------------------------------------------------------
    def _resolve_reference(
        self, sha256: str, explicit: Image | None, *, use_lab_records: bool = True
    ) -> ResolvedReference | None:
        if explicit is not None:
            return ResolvedReference(explicit, "explicit")
        image = self.session.scalar(select(Image).where(Image.sha256 == sha256))
        if image is None:
            ref = self.session.scalar(select(TrustedReference).where(TrustedReference.sha256 == sha256))
            image = ref.image if ref else None
        if image is not None:
            return ResolvedReference(image, "registered_sha256_match")
        if not use_lab_records:
            return None
        versions = self.session.scalars(select(ImageVersion).where(ImageVersion.sha256 == sha256)).all()
        originals = {v.original_image_id for v in versions}
        if len(originals) == 1:
            image = self.session.get(Image, originals.pop())
            if image is not None:
                return ResolvedReference(image, "lab_version", sorted({v.experiment_id for v in versions if v.experiment_id}))
        return None

    def _evidence(
        self,
        *,
        classification: Classification,
        filename: str,
        size: int,
        sha256: str,
        info: DecodedImageInfo | None,
        validation_error: dict[str, Any] | None,
        resolved: ResolvedReference | None,
        check: ReferenceCheck | None,
        submission_bytes: bytes,
    ) -> dict[str, Any]:
        details: dict[str, Any] = {
            "classification": classification.value,
            "explanation": EXPLANATIONS[classification],
            "submitted": {
                "filename": filename,
                "sha256": sha256,
                "file_size": size,
                "valid": info is not None,
                "format": info.format.name if info else None,
                "mime_type": info.format.mime_type if info else None,
                "width": info.width if info else None,
                "height": info.height if info else None,
                "mode": info.mode if info else None,
                "frames": info.frames if info else None,
                "perceptual_hash": info.perceptual_hash if info else None,
                "metadata": info.metadata if info else None,
                "validation_error": validation_error,
            },
            "reference": None,
            "signature": {"status": SignatureStatus.NOT_CHECKED.value, "reasons": []},
            "hash_comparison": None,
            "comparison": {"available": False, "reason": "No reference image."},
            "similar_registered_images": [],
            "notes": [SUPPLEMENTARY_NOTE],
        }
        if classification is Classification.AUTHENTIC:
            details["notes"].append(AUTHENTIC_NOTE)

        if resolved is not None and check is not None:
            image = resolved.image
            details["reference"] = {
                "image_id": image.id,
                "original_filename": image.original_filename,
                "resolution": resolved.method,
                "experiment_ids": resolved.experiment_ids,
                "format": image.image_format,
                "mime_type": image.mime_type,
                "width": image.width,
                "height": image.height,
                "file_size": image.file_size,
                "registered_at": image.registered_at.isoformat(),
            }
            if resolved.method == "lab_version":
                details["notes"].append(LAB_VERSION_NOTE)
            details["signature"] = check.as_dict()
            signed = check.signed_sha256
            details["hash_comparison"] = {
                "submitted_sha256": sha256,
                "signed_reference_sha256": signed,
                "match": bool(signed and digests_equal(sha256, signed)),
                "compared_against": "SHA-256 inside the signed reference record" if signed else None,
            }
            if resolved.method == "explicit":
                other = self.session.scalar(select(Image).where(Image.sha256 == sha256, Image.id != image.id))
                if other is not None:
                    details["matches_other_registered_image"] = {
                        "image_id": other.id,
                        "original_filename": other.original_filename,
                        "note": "The submitted bytes are exactly a different registered image (possible replacement).",
                    }
            details["comparison"] = self._compare(image, check, info, size, submission_bytes)

        if classification is Classification.UNKNOWN and info is not None:
            details["similar_registered_images"] = self._similar_images(info.perceptual_hash)
            if details["similar_registered_images"]:
                details["notes"].append(
                    "Visually similar registered images were found by perceptual hash. Similarity is a hint, not "
                    "authenticity. Verify again with one of them selected as the reference to compare exactly."
                )
        return details

    def _compare(
        self, image: Image, check: ReferenceCheck, info: DecodedImageInfo | None, size: int, submission_bytes: bytes
    ) -> dict[str, Any]:
        result: dict[str, Any] = {
            "available": False,
            "same_format": info.format.name == image.image_format if info else None,
            "same_dimensions": (info.width, info.height) == (image.width, image.height) if info else None,
            "size_difference_bytes": size - image.file_size,
        }
        if info is None:
            result["reason"] = "The submitted file could not be decoded, so only byte-level evidence is available."
            return result
        if check.stored_original_intact is False:
            result["reason"] = (
                "The stored copy of the registered original does not match its fingerprint; visual comparison "
                "against it would be misleading."
            )
            return result
        original_path = self.storage.resolve(image.file_path)
        original_bytes = original_path.read_bytes()
        original_decode = decode_isolated(original_path, self.settings.decode_limits)
        result["available"] = True
        result["perceptual_distance"] = comparison.hamming_distance(image.perceptual_hash, info.perceptual_hash)
        result["perceptual_similarity_threshold"] = comparison.PERCEPTUAL_SIMILARITY_THRESHOLD
        result["metadata_differences"] = comparison.metadata_differences(
            original_decode.get("metadata") if original_decode.get("ok") else None, info.metadata
        )
        try:
            result["pixels"] = comparison.pixel_statistics(original_bytes, submission_bytes, self.settings.max_pixels)
        except Exception:  # noqa: BLE001 - supplementary evidence must not break verification
            logger.exception("Pixel comparison failed")
            result["pixels"] = {"available": False, "reason": "Pixel comparison could not be computed."}
        pixels = result["pixels"]
        result["difference_image_available"] = bool(pixels.get("available") and pixels.get("differing_pixels"))
        return result

    def _similar_images(self, perceptual_hash: str | None, limit: int = 5) -> list[dict[str, Any]]:
        if not perceptual_hash:
            return []
        candidates = []
        for image in self.session.scalars(select(Image).where(Image.perceptual_hash.is_not(None))).all():
            distance = comparison.hamming_distance(perceptual_hash, image.perceptual_hash)
            if distance is not None and distance <= comparison.PERCEPTUAL_SIMILARITY_THRESHOLD:
                candidates.append(
                    {"image_id": image.id, "original_filename": image.original_filename, "perceptual_distance": distance}
                )
        candidates.sort(key=lambda c: (c["perceptual_distance"], c["original_filename"]))
        return candidates[:limit]

    # -- on-demand evidence ------------------------------------------------------------------------------------
    def difference_png(self, record: VerificationRecord) -> bytes | None:
        comp = (record.verification_details or {}).get("comparison") or {}
        if not comp.get("difference_image_available") or not record.reference_image_id or not record.submitted_file_path:
            return None
        image = self.session.get(Image, record.reference_image_id)
        if image is None:
            return None
        original = self.storage.resolve(image.file_path).read_bytes()
        if not digests_equal(sha256_file(self.storage.resolve(image.file_path)), image.sha256):
            return None
        submission = self.storage.resolve(record.submitted_file_path).read_bytes()
        return comparison.difference_image(original, submission, self.settings.max_pixels)
