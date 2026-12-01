"""Canonical trusted-reference records.

A trusted reference is a small JSON document describing a registered image. It is serialised
*canonically* (sorted keys, no insignificant whitespace, ASCII-only) so the exact same bytes are produced
for signing and for verification. The exact signed string is stored in ``trusted_references``.

The record binds together the image identifier, its SHA-256 fingerprint and descriptive facts. Changing
any of them invalidates the Ed25519 signature.
"""

from __future__ import annotations

import json
from dataclasses import dataclass
from datetime import datetime
from typing import Any

from app.defensive.signing import ALGORITHM, ReferenceSigner, SignatureResult

RECORD_SCHEMA = "image-integrity/trusted-reference/v1"


def canonical_json(payload: dict[str, Any]) -> str:
    return json.dumps(payload, sort_keys=True, separators=(",", ":"), ensure_ascii=True, allow_nan=False)


def build_reference_payload(
    *,
    image_id: str,
    sha256: str,
    file_size: int,
    image_format: str,
    mime_type: str,
    width: int,
    height: int,
    original_filename: str,
    registered_at: datetime,
    signing_key_id: str,
) -> dict[str, Any]:
    if registered_at.tzinfo is None:
        raise ValueError("registered_at must be timezone-aware")
    return {
        "schema": RECORD_SCHEMA,
        "algorithm": ALGORITHM,
        "hash_algorithm": "SHA-256",
        "image_id": image_id,
        "sha256": sha256.lower(),
        "file_size": file_size,
        "image_format": image_format,
        "mime_type": mime_type,
        "width": width,
        "height": height,
        "original_filename": original_filename,
        "registered_at": registered_at.isoformat(),
        "signing_key_id": signing_key_id,
    }


@dataclass(frozen=True)
class SignedReference:
    canonical_record: str
    signature: SignatureResult


def sign_reference(signer: ReferenceSigner, payload: dict[str, Any]) -> SignedReference:
    record = canonical_json(payload)
    return SignedReference(canonical_record=record, signature=signer.sign(record.encode("utf-8")))
