"""Validation of untrusted image files.

Two independent checks must agree before a file is accepted as an image:

1. **Magic bytes** identify the real container format from the file content (the extension and the
   client-declared content type are ignored for trust decisions).
2. An **isolated decode** (``decode_worker.py`` in a separate, resource-limited process) proves that
   Pillow, restricted to the same allow-list, can fully decode the file and reports the same format.

SVG and any other format without a recognised binary signature are rejected.
"""

from __future__ import annotations

import json
import subprocess
import sys
from dataclasses import dataclass
from pathlib import Path

from app.core.errors import InvalidImageError, UnsupportedFormatError


@dataclass(frozen=True)
class FormatInfo:
    name: str  # Pillow format name
    mime_type: str
    extension: str


SUPPORTED_FORMATS: dict[str, FormatInfo] = {
    "JPEG": FormatInfo("JPEG", "image/jpeg", "jpg"),
    "PNG": FormatInfo("PNG", "image/png", "png"),
    "GIF": FormatInfo("GIF", "image/gif", "gif"),
    "WEBP": FormatInfo("WEBP", "image/webp", "webp"),
    "BMP": FormatInfo("BMP", "image/bmp", "bmp"),
    "TIFF": FormatInfo("TIFF", "image/tiff", "tiff"),
}

DECODE_WORKER = Path(__file__).with_name("decode_worker.py")


def detect_format(head: bytes) -> FormatInfo | None:
    """Identify the container format from its leading bytes; ``None`` if not on the allow-list."""
    if head.startswith(b"\xff\xd8\xff"):
        return SUPPORTED_FORMATS["JPEG"]
    if head.startswith(b"\x89PNG\r\n\x1a\n"):
        return SUPPORTED_FORMATS["PNG"]
    if head[:6] in (b"GIF87a", b"GIF89a"):
        return SUPPORTED_FORMATS["GIF"]
    if len(head) >= 12 and head[:4] == b"RIFF" and head[8:12] == b"WEBP":
        return SUPPORTED_FORMATS["WEBP"]
    if head.startswith(b"BM") and len(head) >= 14:
        return SUPPORTED_FORMATS["BMP"]
    if head[:4] in (b"II*\x00", b"MM\x00*"):
        return SUPPORTED_FORMATS["TIFF"]
    return None


@dataclass(frozen=True)
class DecodedImageInfo:
    format: FormatInfo
    width: int
    height: int
    mode: str
    frames: int
    has_exif: bool
    perceptual_hash: str | None = None
    metadata: dict | None = None


@dataclass(frozen=True)
class DecodeLimits:
    max_pixels: int
    timeout_seconds: float
    memory_limit_mb: int
    cpu_limit_seconds: int


def decode_isolated(path: Path, limits: DecodeLimits) -> dict:
    """Run the decode worker on ``path`` and return its raw JSON result."""
    cmd = [
        sys.executable,
        "-I",  # isolated mode: ignore PYTHON* env vars, user site-packages, and the script directory
        "-B",  # never write .pyc files (the worker runs with a zero file-size limit)
        str(DECODE_WORKER),
        str(path),
        ",".join(SUPPORTED_FORMATS),
        str(limits.max_pixels),
        str(limits.memory_limit_mb),
        str(limits.cpu_limit_seconds),
    ]
    try:
        proc = subprocess.run(
            cmd,
            capture_output=True,
            timeout=limits.timeout_seconds,
            check=False,
            stdin=subprocess.DEVNULL,
        )
    except subprocess.TimeoutExpired:
        return {"ok": False, "error": "timeout", "message": "decoding exceeded the time limit"}

    if proc.returncode != 0 or not proc.stdout:
        # Killed by a signal (e.g. CPU limit) or crashed while decoding.
        return {"ok": False, "error": "resource_limit", "message": f"decoder exited with status {proc.returncode}"}
    try:
        result = json.loads(proc.stdout)
    except json.JSONDecodeError:
        return {"ok": False, "error": "decode_error", "message": "decoder produced no result"}
    return result if isinstance(result, dict) else {"ok": False, "error": "decode_error", "message": "bad result"}


_DECODE_ERROR_MESSAGES = {
    "decompression_bomb": "Image dimensions exceed the configured pixel limit (possible decompression bomb).",
    "timeout": "Image could not be decoded within the time limit.",
    "resource_limit": "Image decoding exceeded resource limits or crashed the decoder.",
    "format_not_allowed": "Image format is not on the allow-list.",
}


def validate_image_file(path: Path, head: bytes, limits: DecodeLimits) -> DecodedImageInfo:
    """Validate an untrusted file. Raises ``UnsupportedFormatError`` or ``InvalidImageError``."""
    detected = detect_format(head)
    if detected is None:
        raise UnsupportedFormatError(
            "File content is not a supported image format "
            f"({', '.join(SUPPORTED_FORMATS)}). SVG and other formats are not accepted."
        )

    result = decode_isolated(path, limits)
    if not result.get("ok"):
        code = str(result.get("error", "decode_error"))
        raise InvalidImageError(
            _DECODE_ERROR_MESSAGES.get(code, "File could not be decoded as a valid image."),
            details={"reason": code, "detected_format": detected.name},
        )

    decoded_name = result.get("format")
    if decoded_name != detected.name:
        raise InvalidImageError(
            "File signature and decoded format disagree.",
            details={"reason": "format_mismatch", "signature_format": detected.name, "decoded_format": decoded_name},
        )

    return DecodedImageInfo(
        format=detected,
        width=int(result["width"]),
        height=int(result["height"]),
        mode=str(result["mode"]),
        frames=int(result.get("frames", 1)),
        has_exif=bool(result.get("has_exif", False)),
        perceptual_hash=result.get("perceptual_hash"),
        metadata=result.get("metadata"),
    )
