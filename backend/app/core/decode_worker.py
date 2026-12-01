"""Isolated image decoder.

This file is executed as a *separate* Python process (``python -I decode_worker.py ...``) so that a
malformed or malicious image can at worst crash or exhaust this short-lived process, never the API
server. It deliberately imports nothing from the application package.

Usage::

    python -I decode_worker.py <path> <allowed_formats_csv> <max_pixels> <memory_limit_mb> <cpu_seconds>

Writes exactly one JSON object to stdout:

    {"ok": true,  "format": "PNG", "width": 10, "height": 10, "mode": "RGB", "frames": 1, "has_exif": false,
     "perceptual_hash": "<16 hex chars>", "metadata": {...}}
    {"ok": false, "error": "decode_error" | "decompression_bomb" | "format_not_allowed" | "resource_limit",
     "message": "..."}
"""

from __future__ import annotations

import json
import sys
import warnings


def _apply_resource_limits(memory_limit_mb: int, cpu_seconds: int) -> None:
    try:
        import resource  # POSIX only
    except ImportError:  # pragma: no cover - Windows: rely on parent's timeout and pixel limit
        return
    limit = memory_limit_mb * 1024 * 1024
    for name, value in (("RLIMIT_AS", limit), ("RLIMIT_CPU", cpu_seconds), ("RLIMIT_FSIZE", 0)):
        rlimit = getattr(resource, name, None)
        if rlimit is None:
            continue
        try:
            resource.setrlimit(rlimit, (value, value))
        except (ValueError, OSError):  # pragma: no cover - platform refuses; keep other limits
            pass


# TIFF/EXIF tags describing file structure rather than descriptive metadata; omitted from the summary.
_STRUCTURAL_TAGS = {
    256, 257, 258, 259, 262, 273, 277, 278, 279, 284, 317, 322, 323, 324, 325, 330, 338, 339, 513, 514,
    34665, 34853, 40965,
}
_MAX_TAGS = 120
_MAX_VALUE_CHARS = 200


def _describe(value) -> str:
    if isinstance(value, bytes):
        return f"<{len(value)} bytes>"
    text = str(value).replace("\x00", "").strip()
    return text[:_MAX_VALUE_CHARS]


def _metadata_summary(img) -> dict:
    """Readable summary of descriptive metadata, extracted inside the sandboxed worker."""
    from PIL import ExifTags

    exif_out: dict[str, str] = {}
    exif = img.getexif()
    sources = [("", dict(exif.items()))]
    for ifd_tag, prefix in ((0x8769, "ExifIFD:"), (0x8825, "GPS:")):
        try:
            sources.append((prefix, dict(exif.get_ifd(ifd_tag).items())))
        except Exception:  # noqa: BLE001 - malformed sub-IFD: skip it
            pass
    for prefix, items in sources:
        names = ExifTags.GPSTAGS if prefix == "GPS:" else ExifTags.TAGS
        for tag, value in items.items():
            if len(exif_out) >= _MAX_TAGS:
                break
            if not prefix and tag in _STRUCTURAL_TAGS:
                continue
            exif_out[prefix + names.get(tag, f"0x{tag:04X}")] = _describe(value)

    text = {
        str(k)[:80]: _describe(v)
        for k, v in list(img.info.items())[:_MAX_TAGS]
        if isinstance(v, str) and k not in ("transparency",)
    }
    comment = img.info.get("comment")
    if isinstance(comment, bytes) and comment:
        text["comment"] = comment.decode("latin-1")[:_MAX_VALUE_CHARS]
    icc = img.info.get("icc_profile")
    xmp = img.info.get("xmp")
    dpi = img.info.get("dpi")
    return {
        "exif": exif_out,
        "text": text,
        "icc_profile_bytes": len(icc) if isinstance(icc, bytes) and icc else None,
        "xmp_bytes": len(xmp) if isinstance(xmp, (bytes, str)) and xmp else None,
        "dpi": [round(float(d), 2) for d in dpi] if isinstance(dpi, tuple) and len(dpi) == 2 else None,
    }


def _difference_hash(img) -> str:
    """64-bit dHash of the first frame: a *perceptual* fingerprint, not a cryptographic one."""
    from PIL import Image

    small = img.convert("L").resize((9, 8), Image.Resampling.LANCZOS)
    px = small.tobytes()
    bits = 0
    for row in range(8):
        for col in range(8):
            bits = (bits << 1) | (px[row * 9 + col] > px[row * 9 + col + 1])
    return f"{bits:016x}"


def _emit(payload: dict) -> None:
    sys.stdout.write(json.dumps(payload))
    sys.stdout.flush()


def main(argv: list[str]) -> int:
    if len(argv) != 6:
        _emit({"ok": False, "error": "usage", "message": "bad arguments"})
        return 2
    path, allowed_csv, max_pixels, memory_mb, cpu_seconds = argv[1:]
    allowed = [f for f in allowed_csv.split(",") if f]

    _apply_resource_limits(int(memory_mb), int(cpu_seconds))

    from PIL import Image  # imported after limits are in place

    Image.MAX_IMAGE_PIXELS = int(max_pixels)
    warnings.simplefilter("error", Image.DecompressionBombWarning)

    try:
        # Restricting `formats` stops Pillow dispatching to plugins outside the allow-list
        # (e.g. EPS, which would invoke Ghostscript).
        with Image.open(path, formats=allowed) as probe:
            fmt = probe.format
            probe.verify()  # structural checks (e.g. PNG CRCs); object unusable afterwards
        with Image.open(path, formats=allowed) as img:
            width, height = img.size
            frames = int(getattr(img, "n_frames", 1) or 1)
            img.load()  # full decode of the first frame
            has_exif = bool(img.getexif())
            mode = img.mode
            perceptual_hash = _difference_hash(img)
            try:
                metadata = _metadata_summary(img)
            except Exception as exc:  # noqa: BLE001 - metadata is supplementary; never fail validation on it
                metadata = {"error": f"metadata could not be read: {type(exc).__name__}"}
    except (Image.DecompressionBombError, Image.DecompressionBombWarning) as exc:
        _emit({"ok": False, "error": "decompression_bomb", "message": str(exc)[:300]})
        return 0
    except MemoryError:
        _emit({"ok": False, "error": "resource_limit", "message": "memory limit exceeded while decoding"})
        return 0
    except Exception as exc:  # noqa: BLE001 - any decoder failure means "not a valid image"
        _emit({"ok": False, "error": "decode_error", "message": f"{type(exc).__name__}: {exc}"[:300]})
        return 0

    if fmt not in allowed:
        _emit({"ok": False, "error": "format_not_allowed", "message": f"format {fmt} not allowed"})
        return 0

    _emit(
        {
            "ok": True,
            "format": fmt,
            "width": width,
            "height": height,
            "mode": mode,
            "frames": frames,
            "has_exif": has_exif,
            "perceptual_hash": perceptual_hash,
            "metadata": metadata,
        }
    )
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
