"""Verification of trusted reference records (decision D10).

A reference is trusted only if **all** of the following hold:

1. A trusted_references row exists for the image.
2. It was signed by the key this server currently trusts (``signing_key_id`` matches).
3. The Ed25519 signature over the stored canonical record is valid.
4. The stored record is exactly in canonical form and uses the expected schema.
5. The plain database columns agree with the signed record (image ID, SHA-256, size, format, dimensions).

The SHA-256 used for integrity decisions is always the one **inside the signed record**. An attacker who
edits ``images.sha256`` or ``trusted_references.sha256`` without the private key is detected by check 5;
one who edits the record itself is detected by check 3.

The stored original file is also re-hashed. Its state is reported separately (``stored_original_intact``)
because it affects supplementary visual comparison, not the trust in the signed fingerprint.
"""

from __future__ import annotations

import json
from dataclasses import dataclass, field
from typing import Any

from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PublicKey

from app.core.errors import StorageError
from app.core.hashing import digests_equal, is_sha256_hex, sha256_file
from app.core.storage import StorageService
from app.defensive.reference import RECORD_SCHEMA, canonical_json
from app.defensive.signing import verify_signature
from app.models import Image, SignatureStatus


@dataclass
class ReferenceCheck:
    image_id: str
    status: SignatureStatus
    reasons: list[str] = field(default_factory=list)
    signed_record: dict[str, Any] | None = None
    signing_key_id: str | None = None
    stored_original_intact: bool | None = None

    @property
    def trusted(self) -> bool:
        return self.status is SignatureStatus.VALID

    @property
    def signed_sha256(self) -> str | None:
        if not self.trusted or self.signed_record is None:
            return None
        return self.signed_record["sha256"]

    def as_dict(self) -> dict[str, Any]:
        return {
            "status": self.status.value,
            "trusted": self.trusted,
            "reasons": self.reasons,
            "signing_key_id": self.signing_key_id,
            "stored_original_intact": self.stored_original_intact,
        }


_CONSISTENCY_FIELDS = {
    "image_id": "id",
    "sha256": "sha256",
    "file_size": "file_size",
    "image_format": "image_format",
    "mime_type": "mime_type",
    "width": "width",
    "height": "height",
}


def verify_reference(
    image: Image,
    *,
    public_key: Ed25519PublicKey,
    trusted_key_id: str,
    storage: StorageService | None = None,
) -> ReferenceCheck:
    check = ReferenceCheck(image_id=image.id, status=SignatureStatus.INVALID)
    if storage is not None:
        check.stored_original_intact = _stored_original_intact(image, storage)

    ref = image.trusted_reference
    if ref is None:
        check.reasons.append("No trusted reference record exists for this image.")
        return check
    check.signing_key_id = ref.signing_key_id

    if ref.signing_key_id != trusted_key_id:
        check.reasons.append(
            f"Reference was signed by key {ref.signing_key_id}, not by the currently trusted key {trusted_key_id}."
        )
    if not verify_signature(public_key, ref.canonical_record.encode("utf-8"), ref.digital_signature):
        check.reasons.append("Ed25519 signature does not match the stored canonical record.")

    try:
        record = json.loads(ref.canonical_record)
    except (ValueError, TypeError):
        check.reasons.append("Stored reference record is not valid JSON.")
        return check
    if not isinstance(record, dict):
        check.reasons.append("Stored reference record has an unexpected structure.")
        return check
    check.signed_record = record

    if canonical_json(record) != ref.canonical_record:
        check.reasons.append("Stored reference record is not in canonical form.")
    if record.get("schema") != RECORD_SCHEMA:
        check.reasons.append("Stored reference record uses an unknown schema.")
    if not isinstance(record.get("sha256"), str) or not is_sha256_hex(record["sha256"]):
        check.reasons.append("Signed record does not contain a valid SHA-256 fingerprint.")

    for record_key, column in _CONSISTENCY_FIELDS.items():
        if record.get(record_key) != getattr(image, column):
            check.reasons.append(f"Database column images.{column} does not match the signed record.")
    if ref.image_id != image.id or record.get("image_id") != ref.image_id:
        check.reasons.append("Reference record is attached to a different image.")
    if not isinstance(record.get("sha256"), str) or not digests_equal(ref.sha256, record["sha256"]):
        check.reasons.append("Database column trusted_references.sha256 does not match the signed record.")
    if record.get("signing_key_id") != ref.signing_key_id:
        check.reasons.append("Key identifier in the signed record differs from the stored key identifier.")

    if not check.reasons:
        check.status = SignatureStatus.VALID
    return check


def _stored_original_intact(image: Image, storage: StorageService) -> bool | None:
    try:
        path = storage.resolve(image.file_path)
    except StorageError:
        return False
    if not path.is_file():
        return False
    return digests_equal(sha256_file(path), image.sha256)
