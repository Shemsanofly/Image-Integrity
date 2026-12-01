"""Integrity classification rule (specification §7.3).

Precedence, first match wins:

1. INVALID_FILE         the submission failed validation (size, format, isolated decode)
2. UNKNOWN              no trusted reference could be associated with the submission
3. REFERENCE_UNTRUSTED  a reference was found but failed signature / consistency verification
4. AUTHENTIC            submitted SHA-256 == SHA-256 inside the signed reference record
5. MODIFIED             submitted SHA-256 != signed SHA-256

A file is never classified MODIFIED merely because it is unregistered (that is UNKNOWN), and AUTHENTIC
asserts only byte identity with a signed reference, not safety or truthfulness of the content.
Supplementary evidence (visual, metadata, perceptual similarity) is deliberately not an input here.
"""

from __future__ import annotations

from app.core.hashing import digests_equal
from app.models import Classification

EXPLANATIONS: dict[Classification, str] = {
    Classification.AUTHENTIC: (
        "The submitted file is byte-for-byte identical to the registered original: its SHA-256 equals the "
        "fingerprint in a trusted reference whose Ed25519 signature is valid. This says nothing about whether "
        "the file is safe or whether its content is truthful."
    ),
    Classification.MODIFIED: (
        "A trusted reference exists for this image, but the submitted file's SHA-256 differs from the signed "
        "fingerprint. At least one byte differs (pixels, metadata, compression or container). The hash does "
        "not reveal what changed or why; see the supplementary evidence."
    ),
    Classification.UNKNOWN: (
        "No trusted reference is associated with this file. It is not registered, and it was not identified "
        "as a version of a registered image. This is not evidence of tampering. Select the expected reference "
        "image to check it against a specific original."
    ),
    Classification.REFERENCE_UNTRUSTED: (
        "A reference record was found, but it failed digital-signature or consistency verification, so it "
        "cannot be relied on. The reference record may have been altered. No integrity conclusion is drawn."
    ),
    Classification.INVALID_FILE: (
        "The submitted file failed validation (unsupported format, corrupted structure, or resource limits "
        "during decoding). It is recorded as evidence but cannot be treated as a valid image."
    ),
}


def classify(
    *,
    file_valid: bool,
    reference_found: bool,
    reference_trusted: bool,
    submitted_sha256: str | None,
    signed_sha256: str | None,
) -> Classification:
    if not file_valid:
        return Classification.INVALID_FILE
    if not reference_found:
        return Classification.UNKNOWN
    if not reference_trusted or signed_sha256 is None or submitted_sha256 is None:
        return Classification.REFERENCE_UNTRUSTED
    if digests_equal(submitted_sha256, signed_sha256):
        return Classification.AUTHENTIC
    return Classification.MODIFIED
