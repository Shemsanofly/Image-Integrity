"""Isolated image decoder.

This file is executed as a *separate* Python process (``python -I decode_worker.py ...``) so that a
malformed or malicious image can at worst crash or exhaust this short-lived process, never the API
server. It deliberately imports nothing from the application package.

Usage::

    python -I decode_worker.py <path> <allowed_formats_csv> <max_pixels> <memory_limit_mb> <cpu_seconds>

Writes exactly one JSON object to stdout:

    {"ok": true,  "format": "PNG", "width": 10, "height": 10, "mode": "RGB", "frames": 1, "has_exif": false}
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
        }
    )
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
