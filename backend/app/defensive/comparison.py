"""Supplementary comparison between a submission and its reference original (specification §7.4).

Everything here is *evidence for a human*. It never changes the SHA-256-based classification: a
metadata-only change shows 0 % pixel difference yet is MODIFIED, and a recompressed copy may look
identical yet is MODIFIED.

Both inputs have already passed the isolated, resource-limited decoder before these in-process decodes
run (the reference at registration, the submission during verification).
"""

from __future__ import annotations

import io
import warnings
from typing import Any

from PIL import Image, ImageChops

from app.core.image_validation import SUPPORTED_FORMATS

SIGNIFICANT_DIFFERENCE = 8  # per-channel level (0-255) above which a pixel change is counted as significant
PERCEPTUAL_SIMILARITY_THRESHOLD = 10  # dHash Hamming distance (of 64 bits) treated as "visually similar"


def hamming_distance(a: str | None, b: str | None) -> int | None:
    if not a or not b or len(a) != len(b):
        return None
    try:
        return (int(a, 16) ^ int(b, 16)).bit_count()
    except ValueError:
        return None


def _open(data: bytes, max_pixels: int) -> Image.Image:
    # Explicit limit check; Pillow's process-wide MAX_IMAGE_PIXELS is deliberately left untouched.
    with warnings.catch_warnings():
        warnings.simplefilter("error", Image.DecompressionBombWarning)
        img = Image.open(io.BytesIO(data), formats=list(SUPPORTED_FORMATS))
        if img.width * img.height > max_pixels:
            raise ValueError(f"Image exceeds the pixel limit of {max_pixels}.")
        img.load()
    return img


def _rgba(img: Image.Image) -> Image.Image:
    return img if img.mode == "RGBA" else img.convert("RGBA")


def _difference_map(reference: Image.Image, submitted: Image.Image) -> Image.Image:
    """Per-pixel maximum absolute channel difference (L image, 0 = identical)."""
    diff = ImageChops.difference(_rgba(reference), _rgba(submitted))
    channels = diff.split()
    out = channels[0]
    for ch in channels[1:]:
        out = ImageChops.lighter(out, ch)
    return out


def pixel_statistics(reference_bytes: bytes, submitted_bytes: bytes, max_pixels: int) -> dict[str, Any]:
    reference, submitted = _open(reference_bytes, max_pixels), _open(submitted_bytes, max_pixels)
    if reference.size != submitted.size:
        return {
            "available": False,
            "reason": (
                f"Dimensions differ ({reference.width}x{reference.height} vs "
                f"{submitted.width}x{submitted.height}); pixel-by-pixel comparison is not possible."
            ),
        }
    diff = _difference_map(reference, submitted)
    hist = diff.histogram()
    total = reference.width * reference.height
    identical = hist[0]
    significant = sum(hist[SIGNIFICANT_DIFFERENCE + 1 :])
    total_abs = sum(level * count for level, count in enumerate(hist))
    max_diff = max((level for level, count in enumerate(hist) if count), default=0)
    bbox = diff.getbbox()
    return {
        "available": True,
        "total_pixels": total,
        "differing_pixels": total - identical,
        "differing_percent": round(100 * (total - identical) / total, 4),
        "significant_threshold": SIGNIFICANT_DIFFERENCE,
        "significant_pixels": significant,
        "significant_percent": round(100 * significant / total, 4),
        "mean_absolute_difference": round(total_abs / total, 4),
        "max_channel_difference": max_diff,
        "changed_region": list(bbox) if bbox else None,
        "compared_as": "RGBA, first frame",
    }


def difference_image(reference_bytes: bytes, submitted_bytes: bytes, max_pixels: int) -> bytes | None:
    """PNG visualising differences: dimmed greyscale reference, changed pixels in red (brighter = larger)."""
    reference, submitted = _open(reference_bytes, max_pixels), _open(submitted_bytes, max_pixels)
    if reference.size != submitted.size:
        return None
    diff = _difference_map(reference, submitted)
    base = reference.convert("L").point(lambda v: 40 + v // 4).convert("RGB")
    # Amplify so that single-level changes (e.g. recompression noise) are still visible.
    intensity = diff.point(lambda v: 0 if v == 0 else min(255, 96 + v * 8))
    red = Image.merge("RGB", (intensity, Image.new("L", diff.size, 0), Image.new("L", diff.size, 0)))
    mask = diff.point(lambda v: 255 if v else 0)
    out = Image.composite(red, base, mask)
    buf = io.BytesIO()
    out.save(buf, format="PNG")
    return buf.getvalue()


def flatten_metadata(summary: dict[str, Any] | None) -> dict[str, str]:
    if not summary:
        return {}
    flat: dict[str, str] = {}
    for key, value in (summary.get("exif") or {}).items():
        flat[f"EXIF:{key}"] = str(value)
    for key, value in (summary.get("text") or {}).items():
        flat[f"Text:{key}"] = str(value)
    if summary.get("icc_profile_bytes"):
        flat["ICC profile"] = f"{summary['icc_profile_bytes']} bytes"
    if summary.get("xmp_bytes"):
        flat["XMP"] = f"{summary['xmp_bytes']} bytes"
    if summary.get("dpi"):
        flat["DPI"] = "x".join(str(v) for v in summary["dpi"])
    return flat


def metadata_differences(reference: dict[str, Any] | None, submitted: dict[str, Any] | None) -> dict[str, Any]:
    ref, sub = flatten_metadata(reference), flatten_metadata(submitted)
    return {
        "added": {k: sub[k] for k in sorted(sub.keys() - ref.keys())},
        "removed": {k: ref[k] for k in sorted(ref.keys() - sub.keys())},
        "changed": {k: {"reference": ref[k], "submitted": sub[k]} for k in sorted(ref.keys() & sub.keys()) if ref[k] != sub[k]},
        "unchanged_count": sum(1 for k in ref.keys() & sub.keys() if ref[k] == sub[k]),
        "identical": ref == sub,
    }
