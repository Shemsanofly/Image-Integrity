"""SHA-256 fingerprinting utilities.

SHA-256 is used as the cryptographic fingerprint of an image *file*: any change to any byte (pixels,
metadata, container structure, compression) produces a different digest. It says nothing about visual
similarity or about the intent of a change.
"""

from __future__ import annotations

import hashlib
import hmac
from pathlib import Path
from typing import BinaryIO

CHUNK_SIZE = 1024 * 1024
SHA256_HEX_LENGTH = 64


def sha256_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def sha256_stream(stream: BinaryIO, chunk_size: int = CHUNK_SIZE) -> str:
    digest = hashlib.sha256()
    while chunk := stream.read(chunk_size):
        digest.update(chunk)
    return digest.hexdigest()


def sha256_file(path: Path, chunk_size: int = CHUNK_SIZE) -> str:
    with path.open("rb") as handle:
        return sha256_stream(handle, chunk_size)


def is_sha256_hex(value: str) -> bool:
    return len(value) == SHA256_HEX_LENGTH and all(c in "0123456789abcdef" for c in value)


def digests_equal(a: str, b: str) -> bool:
    """Constant-time comparison of two hex digests (case-insensitive)."""
    return hmac.compare_digest(a.lower().encode("ascii"), b.lower().encode("ascii"))
