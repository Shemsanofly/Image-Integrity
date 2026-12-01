"""Attack category 2: geometric transformations."""

from __future__ import annotations

from typing import Annotated, Literal

from PIL import Image
from pydantic import Field, model_validator

from app.offensive.base import (
    AttackContext,
    AttackOutput,
    AttackPreconditionError,
    NoParams,
    Operation,
    Params,
    open_image,
    reencode_like_source,
    to_working_mode,
)
from app.offensive.pixel import RGB, Quality

CATEGORY = "transform"

Resample = Literal["nearest", "bilinear", "bicubic", "lanczos"]
_RESAMPLE = {
    "nearest": Image.Resampling.NEAREST,
    "bilinear": Image.Resampling.BILINEAR,
    "bicubic": Image.Resampling.BICUBIC,
    "lanczos": Image.Resampling.LANCZOS,
}


class CropParams(Params):
    x: Annotated[int, Field(ge=0)]
    y: Annotated[int, Field(ge=0)]
    width: Annotated[int, Field(ge=1)]
    height: Annotated[int, Field(ge=1)]
    output_quality: Quality = 95


def crop(ctx: AttackContext, p: CropParams) -> AttackOutput:
    src = open_image(ctx.source, ctx.max_pixels)
    w, h = src.size
    if p.x + p.width > w or p.y + p.height > h:
        raise AttackPreconditionError(
            f"Crop box ({p.x}, {p.y}, {p.width}x{p.height}) exceeds the {w}x{h} image."
        )
    if (p.x, p.y, p.width, p.height) == (0, 0, w, h):
        raise AttackPreconditionError("Crop box covers the whole image; nothing would be cropped.")
    img = to_working_mode(src).crop((p.x, p.y, p.x + p.width, p.y + p.height))
    return reencode_like_source(img, src, ctx.source, p.output_quality)


class ResizeParams(Params):
    width: Annotated[int | None, Field(ge=1, le=100_000)] = None
    height: Annotated[int | None, Field(ge=1, le=100_000)] = None
    scale: Annotated[float | None, Field(gt=0.0, le=10.0)] = None
    resample: Resample = "lanczos"
    output_quality: Quality = 95

    @model_validator(mode="after")
    def _one_mode(self) -> ResizeParams:
        explicit = self.width is not None or self.height is not None
        if explicit == (self.scale is not None):
            raise ValueError("give either width and height, or scale")
        if explicit and (self.width is None or self.height is None):
            raise ValueError("width and height must both be given")
        return self


def resize(ctx: AttackContext, p: ResizeParams) -> AttackOutput:
    src = open_image(ctx.source, ctx.max_pixels)
    if p.scale is not None:
        size = (max(1, round(src.width * p.scale)), max(1, round(src.height * p.scale)))
    else:
        size = (p.width or 1, p.height or 1)
    if size[0] * size[1] > ctx.max_pixels:
        raise AttackPreconditionError(
            f"Resized image would have {size[0] * size[1]} pixels, above the limit of {ctx.max_pixels}."
        )
    if size == src.size:
        raise AttackPreconditionError("Target size equals the current size; use a different size.")
    img = to_working_mode(src).resize(size, _RESAMPLE[p.resample])
    out = reencode_like_source(img, src, ctx.source, p.output_quality)
    out.details["new_size"] = list(size)
    return out


class RotateParams(Params):
    angle: Annotated[float, Field(ge=-360, le=360, description="Degrees, counter-clockwise.")]
    expand: bool = True
    fill_color: RGB = [0, 0, 0]
    resample: Literal["nearest", "bilinear", "bicubic"] = "bicubic"
    output_quality: Quality = 95


def rotate(ctx: AttackContext, p: RotateParams) -> AttackOutput:
    src = open_image(ctx.source, ctx.max_pixels)
    img = to_working_mode(src)
    normalised = p.angle % 360
    if normalised == 0:
        raise AttackPreconditionError("A rotation by a multiple of 360 degrees does not change the image.")
    exact = {90: Image.Transpose.ROTATE_90, 180: Image.Transpose.ROTATE_180, 270: Image.Transpose.ROTATE_270}
    if normalised in exact and p.expand:
        rotated = img.transpose(exact[int(normalised)])  # lossless pixel permutation
        method = "transpose"
    else:
        fill = tuple(p.fill_color) + ((255,) if img.mode == "RGBA" else ())
        rotated = img.rotate(p.angle, resample=_RESAMPLE[p.resample], expand=p.expand, fillcolor=fill)
        method = "resample"
    if rotated.width * rotated.height > ctx.max_pixels:
        raise AttackPreconditionError("Rotated image would exceed the pixel limit.")
    out = reencode_like_source(rotated, src, ctx.source, p.output_quality)
    out.details.update({"method": method, "new_size": list(rotated.size)})
    return out


class FlipParams(NoParams):
    output_quality: Quality = 95


def _flip(direction: Image.Transpose):
    def run(ctx: AttackContext, p: FlipParams) -> AttackOutput:
        src = open_image(ctx.source, ctx.max_pixels)
        return reencode_like_source(to_working_mode(src).transpose(direction), src, ctx.source, p.output_quality)

    return run


OPERATIONS = [
    Operation(CATEGORY, "crop", "Crop", "Keep only a rectangular region.", CropParams, crop, True),
    Operation(CATEGORY, "resize", "Resize", "Change dimensions (explicit size or scale factor).",
              ResizeParams, resize, True),
    Operation(CATEGORY, "rotate", "Rotate", "Rotate counter-clockwise by an angle.", RotateParams, rotate, True),
    Operation(CATEGORY, "flip_horizontal", "Horizontal flip", "Mirror left-right.", FlipParams,
              _flip(Image.Transpose.FLIP_LEFT_RIGHT), True),
    Operation(CATEGORY, "flip_vertical", "Vertical flip", "Mirror top-bottom.", FlipParams,
              _flip(Image.Transpose.FLIP_TOP_BOTTOM), True),
]
