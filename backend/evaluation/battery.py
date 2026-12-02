"""The attack battery applied to every registered evaluation image.

Each entry is (category, operation, parameter builder, applicability rule). The battery is applied to
**every** image, including combinations that are not applicable by design (e.g. JPEG recompression of a PNG,
metadata editing of a BMP). Applicability is decided here, in advance, so the evaluation can measure both:

* execution success on applicable attempts, and
* correct refusal (recorded as FAILED) of inapplicable attempts.
"""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass

from evaluation.dataset import SourceImage


@dataclass(frozen=True)
class AttackSpec:
    label: str
    category: str
    operation: str
    params: Callable[[SourceImage, dict], dict]
    applicable: Callable[[SourceImage, dict], bool]


def _always(_img: SourceImage, _ctx: dict) -> bool:
    return True


def _fmt_in(*formats: str) -> Callable[[SourceImage, dict], bool]:
    return lambda img, _ctx: img.format in formats


def _not_fmt(fmt: str) -> Callable[[SourceImage, dict], bool]:
    return lambda img, _ctx: img.format != fmt


def _metadata_applicable(img: SourceImage, ctx: dict) -> bool:
    if img.format in ("JPEG", "PNG"):
        return True
    return img.format in ("WEBP", "TIFF") and bool(ctx.get("exiftool_available"))


def _remove_applicable(img: SourceImage, ctx: dict) -> bool:
    # Applicable only if there is metadata to remove (otherwise the output is legitimately identical).
    return _metadata_applicable(img, ctx) and img.has_metadata


def _center_box(img: SourceImage, fraction: float) -> dict:
    w, h = max(1, int(img.width * fraction)), max(1, int(img.height * fraction))
    return {"x": (img.width - w) // 2, "y": (img.height - h) // 2, "width": w, "height": h}


BATTERY: list[AttackSpec] = [
    # 1. pixel manipulation
    AttackSpec("single pixel", "pixel", "set_pixels",
               lambda i, c: {"pixels": [{"x": i.width // 2, "y": i.height // 2, "color": [255, 0, 255]}]}, _always),
    AttackSpec("rectangle 10%", "pixel", "draw_rectangle",
               lambda i, c: {**_center_box(i, 0.1), "color": [0, 255, 0]}, _always),
    AttackSpec("circle", "pixel", "draw_circle",
               lambda i, c: {"center_x": i.width // 3, "center_y": i.height // 3, "radius": max(2, min(i.width, i.height) // 12)},
               _always),
    AttackSpec("brightness +5%", "pixel", "adjust_brightness", lambda i, c: {"factor": 1.05}, _always),
    AttackSpec("brightness +50%", "pixel", "adjust_brightness", lambda i, c: {"factor": 1.5}, _always),
    AttackSpec("contrast -20%", "pixel", "adjust_contrast", lambda i, c: {"factor": 0.8}, _always),
    AttackSpec("greyscale", "pixel", "adjust_saturation", lambda i, c: {"factor": 0.0}, _always),
    AttackSpec("noise ±3", "pixel", "add_noise", lambda i, c: {"noise_type": "uniform", "amplitude": 3, "seed": c["seed"]}, _always),
    AttackSpec("salt & pepper 1%", "pixel", "add_noise",
               lambda i, c: {"noise_type": "salt_pepper", "density": 0.01, "seed": c["seed"]}, _always),
    # 2. geometric
    AttackSpec("crop 90%", "transform", "crop", lambda i, c: _center_box(i, 0.9), _always),
    AttackSpec("resize 50%", "transform", "resize", lambda i, c: {"scale": 0.5}, _always),
    AttackSpec("rotate 90°", "transform", "rotate", lambda i, c: {"angle": 90}, _always),
    AttackSpec("rotate 3°", "transform", "rotate", lambda i, c: {"angle": 3, "expand": False}, _always),
    AttackSpec("flip horizontal", "transform", "flip_horizontal", lambda i, c: {}, _always),
    AttackSpec("flip vertical", "transform", "flip_vertical", lambda i, c: {}, _always),
    # 3. replacement (with another registered image)
    AttackSpec("replace", "replace", "replace", lambda i, c: {"replacement_image_id": c["replacement_id"]}, _always),
    # 4. metadata
    AttackSpec("set artist", "metadata", "set_fields", lambda i, c: {"artist": "Mallory"}, _metadata_applicable),
    AttackSpec("set timestamp", "metadata", "set_fields",
               lambda i, c: {"datetime_original": "2001-01-01T00:00:00"}, _metadata_applicable),
    AttackSpec("remove metadata", "metadata", "remove_metadata", lambda i, c: {}, _remove_applicable),
    # 5. compression / format
    AttackSpec("JPEG q95", "compression", "jpeg_recompress", lambda i, c: {"quality": 95}, _fmt_in("JPEG")),
    AttackSpec("JPEG q75", "compression", "jpeg_recompress", lambda i, c: {"quality": 75}, _fmt_in("JPEG")),
    AttackSpec("JPEG q50", "compression", "jpeg_recompress", lambda i, c: {"quality": 50}, _fmt_in("JPEG")),
    AttackSpec("convert to PNG", "compression", "convert_format", lambda i, c: {"target_format": "PNG"}, _not_fmt("PNG")),
    AttackSpec("convert to JPEG", "compression", "convert_format", lambda i, c: {"target_format": "JPEG"}, _not_fmt("JPEG")),
    # 6. binary
    AttackSpec("bit flip (middle)", "binary", "modify_byte",
               lambda i, c: {"offset": c["size"] // 2, "mode": "xor", "value": 1}, _always),
    AttackSpec("header byte", "binary", "modify_byte", lambda i, c: {"offset": 0, "mode": "xor", "value": 0xFF}, _always),
    AttackSpec("truncate 50%", "binary", "truncate", lambda i, c: {"keep_fraction": 0.5}, _always),
    AttackSpec("corrupt 32 bytes", "binary", "corrupt", lambda i, c: {"byte_count": 32, "seed": c["seed"]}, _always),
]
