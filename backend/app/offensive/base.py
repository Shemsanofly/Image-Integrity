"""Shared types and helpers for the offensive (tampering simulation) engine.

Every attack operation is a function ``(AttackContext, params) -> AttackOutput``:

* It receives the original's bytes **in memory** and never has access to a writable path to the original.
* It returns *new* bytes. Persisting them as a version, hashing them and checking whether they still decode
  is the job of ``app.services.attacks``, not of the operation.
* It raises :class:`AttackPreconditionError` when it cannot be applied to this particular image
  (e.g. a crop box outside the image, metadata editing on a format without a metadata container).
  Such attempts are recorded as FAILED experiments.

Decoding here happens in-process. That is acceptable because operations only ever decode **registered**
images, which already passed the isolated, resource-limited validation at registration time. Every output
produced by an operation is checked again by the isolated decoder before it is recorded.
"""

from __future__ import annotations

import io
import warnings
from collections.abc import Callable
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from PIL import Image
from pydantic import BaseModel, ConfigDict

from app.core.image_validation import SUPPORTED_FORMATS, FormatInfo


class AttackPreconditionError(Exception):
    """The operation cannot be applied to this image with these parameters."""

    def __init__(self, message: str) -> None:
        super().__init__(message)
        self.message = message


class Params(BaseModel):
    """Base for operation parameter models: unknown fields are rejected."""

    model_config = ConfigDict(extra="forbid")


class NoParams(Params):
    pass


@dataclass(frozen=True)
class SourceImage:
    image_id: str
    data: bytes
    format: FormatInfo
    width: int
    height: int
    sha256: str


@dataclass
class AttackContext:
    source: SourceImage
    max_pixels: int
    tmp_dir: Path
    replacement: SourceImage | None = None
    exiftool_path: str | None = None


@dataclass
class AttackOutput:
    data: bytes
    format: FormatInfo  # container format the output is written as (determines the stored extension)
    details: dict[str, Any] = field(default_factory=dict)
    # Parameters actually used, when the operation filled in values (e.g. a generated random seed).
    effective_parameters: dict[str, Any] | None = None


OperationFunc = Callable[[AttackContext, Any], AttackOutput]


@dataclass(frozen=True)
class Operation:
    category: str
    name: str
    title: str
    description: str
    params_model: type[Params]
    func: OperationFunc
    reencodes_pixels: bool  # True if the image is decoded and re-encoded (lossy formats change further)


# --- decoding / encoding helpers ------------------------------------------------------------------------

ALPHA_MODES = {"RGBA", "LA", "PA", "RGBa", "La"}


def open_image(source: SourceImage, max_pixels: int) -> Image.Image:
    """Decode the first frame of a registered image (allow-listed formats only).

    The pixel limit is checked explicitly instead of changing Pillow's process-wide MAX_IMAGE_PIXELS.
    """
    with warnings.catch_warnings():
        warnings.simplefilter("error", Image.DecompressionBombWarning)
        img = Image.open(io.BytesIO(source.data), formats=list(SUPPORTED_FORMATS))
        if img.width * img.height > max_pixels:
            raise AttackPreconditionError(f"Image exceeds the pixel limit of {max_pixels}.")
        img.load()
    return img


def has_alpha(img: Image.Image) -> bool:
    return img.mode in ALPHA_MODES or "transparency" in img.info


def to_working_mode(img: Image.Image) -> Image.Image:
    """Convert to RGB or RGBA so that every pixel operation behaves the same across source modes."""
    target = "RGBA" if has_alpha(img) else "RGB"
    return img if img.mode == target else img.convert(target)


def apply_to_rgb(img: Image.Image, fn: Callable[[Image.Image], Image.Image]) -> Image.Image:
    """Apply ``fn`` to the colour channels only, leaving any alpha channel untouched."""
    img = to_working_mode(img)
    if img.mode == "RGBA":
        rgb, alpha = img.convert("RGB"), img.getchannel("A")
        out = fn(rgb).convert("RGB")
        out.putalpha(alpha)
        return out
    return fn(img).convert("RGB")


@dataclass
class EncodeResult:
    data: bytes
    format: FormatInfo
    preserved_metadata: list[str]


def source_metadata(img: Image.Image) -> tuple[bytes | None, bytes | None]:
    exif = img.info.get("exif")
    icc = img.info.get("icc_profile")
    return (exif if isinstance(exif, bytes) and exif else None, icc if isinstance(icc, bytes) and icc else None)


def encode_image(
    img: Image.Image,
    fmt: FormatInfo,
    *,
    quality: int = 95,
    exif: bytes | None = None,
    icc_profile: bytes | None = None,
    background: tuple[int, int, int] = (255, 255, 255),
    subsampling: str | None = None,
) -> EncodeResult:
    """Encode ``img`` as ``fmt``. EXIF and ICC data are carried over where the target format supports them."""
    kwargs: dict[str, Any] = {}
    preserved: list[str] = []
    name = fmt.name

    if name == "JPEG":
        if img.mode in ALPHA_MODES or img.mode == "P":
            rgba = img.convert("RGBA")
            flat = Image.new("RGB", rgba.size, background)
            flat.paste(rgba, mask=rgba.getchannel("A"))
            img = flat
        elif img.mode not in ("RGB", "L", "CMYK"):
            img = img.convert("RGB")
        kwargs["quality"] = quality
        if subsampling:
            kwargs["subsampling"] = subsampling
    elif name == "PNG":
        if img.mode == "CMYK":
            img = img.convert("RGB")
    elif name == "GIF":
        if img.mode not in ("P", "L"):
            img = img.convert("RGBA").quantize(colors=256) if has_alpha(img) else img.convert("RGB").quantize(256)
    elif name == "WEBP":
        img = img.convert("RGBA") if has_alpha(img) else img.convert("RGB")
        kwargs["quality"] = quality
    elif name == "BMP":
        if img.mode not in ("1", "L", "P", "RGB", "RGBA"):
            img = img.convert("RGBA") if has_alpha(img) else img.convert("RGB")
    elif name == "TIFF":
        if img.mode == "P":
            img = img.convert("RGBA") if has_alpha(img) else img.convert("RGB")

    if name in ("JPEG", "PNG", "WEBP"):
        if exif:
            kwargs["exif"] = exif
            preserved.append("exif")
        if icc_profile:
            kwargs["icc_profile"] = icc_profile
            preserved.append("icc_profile")

    buf = io.BytesIO()
    img.save(buf, format=name, **kwargs)
    return EncodeResult(data=buf.getvalue(), format=fmt, preserved_metadata=preserved)


def reencode_like_source(img: Image.Image, source_img: Image.Image, source: SourceImage, quality: int) -> AttackOutput:
    """Encode a modified image back into the source's format, carrying over EXIF/ICC where possible."""
    exif, icc = source_metadata(source_img)
    result = encode_image(img, source.format, quality=quality, exif=exif, icc_profile=icc)
    frames = int(getattr(source_img, "n_frames", 1) or 1)
    details: dict[str, Any] = {
        "reencoded": True,
        "output_format": source.format.name,
        "preserved_metadata": result.preserved_metadata,
    }
    if source.format.name in ("JPEG", "WEBP"):
        details["encoder_quality"] = quality
    if frames > 1:
        details["note"] = f"Source has {frames} frames; only the first frame was processed and saved."
    return AttackOutput(data=result.data, format=source.format, details=details)


def format_info(name: str) -> FormatInfo:
    return SUPPORTED_FORMATS[name]
