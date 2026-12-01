"""Attack category 5: compression and format manipulation."""

from __future__ import annotations

from typing import Annotated, Literal

from pydantic import Field

from app.offensive.base import (
    AttackContext,
    AttackOutput,
    AttackPreconditionError,
    Operation,
    Params,
    encode_image,
    format_info,
    open_image,
    source_metadata,
)
from app.offensive.pixel import RGB

CATEGORY = "compression"

QualityLevel = Annotated[int, Field(ge=1, le=100)]


class RecompressParams(Params):
    quality: QualityLevel = 75
    subsampling: Literal["4:4:4", "4:2:2", "4:2:0"] | None = None
    preserve_metadata: bool = Field(default=True, description="Carry over EXIF and ICC profile.")


def jpeg_recompress(ctx: AttackContext, p: RecompressParams) -> AttackOutput:
    if ctx.source.format.name != "JPEG":
        raise AttackPreconditionError(
            f"JPEG recompression requires a JPEG source; this image is {ctx.source.format.name}. "
            "Use convert_format instead."
        )
    src = open_image(ctx.source, ctx.max_pixels)
    exif, icc = source_metadata(src) if p.preserve_metadata else (None, None)
    result = encode_image(src, ctx.source.format, quality=p.quality, exif=exif, icc_profile=icc,
                          subsampling=p.subsampling)
    return AttackOutput(
        data=result.data,
        format=result.format,
        details={
            "reencoded": True,
            "quality": p.quality,
            "subsampling": p.subsampling or "encoder default",
            "preserved_metadata": result.preserved_metadata,
            "size_change_bytes": len(result.data) - len(ctx.source.data),
        },
    )


class ConvertParams(Params):
    target_format: Literal["JPEG", "PNG", "WEBP", "BMP", "TIFF", "GIF"]
    quality: Annotated[QualityLevel, Field(description="Used for lossy targets (JPEG, WebP).")] = 90
    preserve_metadata: bool = True
    background: Annotated[RGB, Field(description="Colour used to flatten transparency for JPEG.")] = [255, 255, 255]


def convert_format(ctx: AttackContext, p: ConvertParams) -> AttackOutput:
    if p.target_format == ctx.source.format.name:
        raise AttackPreconditionError(f"The image is already {p.target_format}; choose a different target format.")
    src = open_image(ctx.source, ctx.max_pixels)
    exif, icc = source_metadata(src) if p.preserve_metadata else (None, None)
    target = format_info(p.target_format)
    result = encode_image(src, target, quality=p.quality, exif=exif, icc_profile=icc,
                          background=tuple(p.background))  # type: ignore[arg-type]
    details = {
        "reencoded": True,
        "source_format": ctx.source.format.name,
        "target_format": target.name,
        "preserved_metadata": result.preserved_metadata,
        "size_change_bytes": len(result.data) - len(ctx.source.data),
    }
    if target.name in ("JPEG", "WEBP"):
        details["quality"] = p.quality
    if target.name == "GIF":
        details["note"] = "GIF is limited to a 256-colour palette; colours were quantised."
    return AttackOutput(data=result.data, format=target, details=details)


OPERATIONS = [
    Operation(CATEGORY, "jpeg_recompress", "JPEG recompression",
              "Decode and re-encode a JPEG at a chosen quality level.", RecompressParams, jpeg_recompress, True),
    Operation(CATEGORY, "convert_format", "Format conversion",
              "Convert to another format (e.g. PNG to JPEG, JPEG to PNG).", ConvertParams, convert_format, True),
]
