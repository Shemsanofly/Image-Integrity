"""Attack category 1: pixel manipulation."""

from __future__ import annotations

import random
import secrets
from typing import Annotated, Literal

from PIL import Image, ImageChops, ImageDraw, ImageEnhance
from pydantic import Field, model_validator

from app.offensive.base import (
    AttackContext,
    AttackOutput,
    AttackPreconditionError,
    Operation,
    Params,
    apply_to_rgb,
    open_image,
    reencode_like_source,
    to_working_mode,
)

CATEGORY = "pixel"

Channel = Annotated[int, Field(ge=0, le=255)]
RGB = Annotated[list[Channel], Field(min_length=3, max_length=3, description="[red, green, blue], 0-255")]
Quality = Annotated[
    int, Field(ge=1, le=100, description="Encoder quality when the source format is lossy (JPEG/WebP).")
]
Coordinate = Annotated[int, Field(ge=0, le=1_000_000)]


def _check_point(x: int, y: int, width: int, height: int) -> None:
    if x >= width or y >= height:
        raise AttackPreconditionError(f"Point ({x}, {y}) lies outside the {width}x{height} image.")


# --- set_pixels -------------------------------------------------------------------------------------------


class PixelChange(Params):
    x: Coordinate
    y: Coordinate
    color: RGB


class SetPixelsParams(Params):
    pixels: Annotated[list[PixelChange], Field(min_length=1, max_length=1000)]
    output_quality: Quality = 95


def set_pixels(ctx: AttackContext, p: SetPixelsParams) -> AttackOutput:
    src = open_image(ctx.source, ctx.max_pixels)
    img = to_working_mode(src).copy()
    for change in p.pixels:
        _check_point(change.x, change.y, *img.size)
        color = tuple(change.color) + ((255,) if img.mode == "RGBA" else ())
        img.putpixel((change.x, change.y), color)
    out = reencode_like_source(img, src, ctx.source, p.output_quality)
    out.details["pixels_changed"] = len(p.pixels)
    return out


# --- shapes -----------------------------------------------------------------------------------------------


class RectangleParams(Params):
    x: Coordinate
    y: Coordinate
    width: Annotated[int, Field(ge=1, le=1_000_000)]
    height: Annotated[int, Field(ge=1, le=1_000_000)]
    color: RGB = [255, 0, 0]
    filled: bool = True
    outline_width: Annotated[int, Field(ge=1, le=1000)] = 3
    output_quality: Quality = 95


def draw_rectangle(ctx: AttackContext, p: RectangleParams) -> AttackOutput:
    src = open_image(ctx.source, ctx.max_pixels)
    img = to_working_mode(src).copy()
    _check_point(p.x, p.y, *img.size)
    box = (p.x, p.y, min(p.x + p.width, img.width) - 1, min(p.y + p.height, img.height) - 1)
    draw = ImageDraw.Draw(img)
    color = tuple(p.color)
    if p.filled:
        draw.rectangle(box, fill=color)
    else:
        draw.rectangle(box, outline=color, width=p.outline_width)
    out = reencode_like_source(img, src, ctx.source, p.output_quality)
    out.details["drawn_box"] = list(box)
    return out


class CircleParams(Params):
    center_x: Coordinate
    center_y: Coordinate
    radius: Annotated[int, Field(ge=1, le=1_000_000)]
    color: RGB = [255, 0, 0]
    filled: bool = True
    outline_width: Annotated[int, Field(ge=1, le=1000)] = 3
    output_quality: Quality = 95


def draw_circle(ctx: AttackContext, p: CircleParams) -> AttackOutput:
    src = open_image(ctx.source, ctx.max_pixels)
    img = to_working_mode(src).copy()
    _check_point(p.center_x, p.center_y, *img.size)
    box = (p.center_x - p.radius, p.center_y - p.radius, p.center_x + p.radius, p.center_y + p.radius)
    draw = ImageDraw.Draw(img)
    color = tuple(p.color)
    if p.filled:
        draw.ellipse(box, fill=color)
    else:
        draw.ellipse(box, outline=color, width=p.outline_width)
    return reencode_like_source(img, src, ctx.source, p.output_quality)


# --- enhancement ------------------------------------------------------------------------------------------


class FactorParams(Params):
    factor: Annotated[
        float, Field(ge=0.0, le=5.0, description="1.0 leaves the image visually unchanged; <1 reduces, >1 increases.")
    ]
    output_quality: Quality = 95


def _enhance(enhancer: type[ImageEnhance._Enhance]):
    def run(ctx: AttackContext, p: FactorParams) -> AttackOutput:
        src = open_image(ctx.source, ctx.max_pixels)
        img = apply_to_rgb(src, lambda rgb: enhancer(rgb).enhance(p.factor))
        out = reencode_like_source(img, src, ctx.source, p.output_quality)
        out.details["factor"] = p.factor
        return out

    return run


# --- noise ------------------------------------------------------------------------------------------------


class NoiseParams(Params):
    noise_type: Literal["uniform", "salt_pepper"] = "uniform"
    amplitude: Annotated[int | None, Field(ge=1, le=128, description="uniform: max change per channel")] = None
    density: Annotated[
        float | None, Field(gt=0.0, le=0.5, description="salt_pepper: fraction of pixels affected")
    ] = None
    seed: Annotated[int | None, Field(ge=0, lt=2**63, description="Omit to generate one (it is recorded).")] = None
    output_quality: Quality = 95

    @model_validator(mode="after")
    def _check_strength(self) -> NoiseParams:
        if self.noise_type == "uniform" and self.amplitude is None:
            self.amplitude = 20
        if self.noise_type == "salt_pepper" and self.density is None:
            self.density = 0.02
        if self.noise_type == "uniform" and self.density is not None:
            raise ValueError("density applies only to salt_pepper noise")
        if self.noise_type == "salt_pepper" and self.amplitude is not None:
            raise ValueError("amplitude applies only to uniform noise")
        return self


def _random_layer(rng: random.Random, size: tuple[int, int], mode: str) -> Image.Image:
    channels = len(mode)
    return Image.frombytes(mode, size, rng.randbytes(size[0] * size[1] * channels))


def add_noise(ctx: AttackContext, p: NoiseParams) -> AttackOutput:
    seed = p.seed if p.seed is not None else secrets.randbits(62)
    rng = random.Random(seed)
    src = open_image(ctx.source, ctx.max_pixels)

    if p.noise_type == "uniform":
        amplitude = p.amplitude or 20

        def noisy(rgb: Image.Image) -> Image.Image:
            # rgb + U[0,A] - U[0,A]: zero-mean, bounded by +/-A, computed in C via Pillow (deterministic per seed).
            scale = amplitude / 255.0
            plus = _random_layer(rng, rgb.size, "RGB").point(lambda v: int(v * scale))
            minus = _random_layer(rng, rgb.size, "RGB").point(lambda v: int(v * scale))
            return ImageChops.subtract(ImageChops.add(rgb, plus), minus)

    else:
        density = p.density or 0.02
        threshold = int(round(density * 128))

        def noisy(rgb: Image.Image) -> Image.Image:
            r = _random_layer(rng, rgb.size, "L")
            salt = r.point(lambda v: 255 if v < threshold else 0)
            pepper = r.point(lambda v: 255 if 128 <= v < 128 + threshold else 0)
            out = rgb.copy()
            out.paste((255, 255, 255), mask=salt)
            out.paste((0, 0, 0), mask=pepper)
            return out

    img = apply_to_rgb(src, noisy)
    out = reencode_like_source(img, src, ctx.source, p.output_quality)
    out.details["seed"] = seed
    out.effective_parameters = {**p.model_dump(), "seed": seed}
    return out


OPERATIONS = [
    Operation(CATEGORY, "set_pixels", "Change selected pixels",
              "Set individual pixels to given RGB values.", SetPixelsParams, set_pixels, True),
    Operation(CATEGORY, "draw_rectangle", "Add rectangle",
              "Draw a filled or outlined rectangle.", RectangleParams, draw_rectangle, True),
    Operation(CATEGORY, "draw_circle", "Add circle",
              "Draw a filled or outlined circle.", CircleParams, draw_circle, True),
    Operation(CATEGORY, "adjust_brightness", "Change brightness",
              "Scale brightness by a factor.", FactorParams, _enhance(ImageEnhance.Brightness), True),
    Operation(CATEGORY, "adjust_contrast", "Change contrast",
              "Scale contrast by a factor.", FactorParams, _enhance(ImageEnhance.Contrast), True),
    Operation(CATEGORY, "adjust_saturation", "Change saturation",
              "Scale colour saturation by a factor (0 = greyscale).", FactorParams,
              _enhance(ImageEnhance.Color), True),
    Operation(CATEGORY, "add_noise", "Add controlled noise",
              "Add reproducible uniform or salt-and-pepper noise (seeded).", NoiseParams, add_noise, True),
]
