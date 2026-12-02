"""Reproducible labelled dataset of source images.

Images are generated procedurally from a seed (no third-party photographs are downloaded, so there is no
question of permission). Content types mimic common cases: natural-looking scenes and textures, synthetic
graphics, fractal detail and scanned documents. A directory of the user's own images can be supplied instead
(``--images-dir``); those are used as-is.

Limitation: procedurally generated images are not real camera photographs (no real sensor noise, camera
EXIF, or editing history). For SHA-256 integrity checks the content does not change the outcome, but the
supplementary statistics (pixel difference, perceptual distance) may differ on real photographs.
"""

from __future__ import annotations

import io
import random
from dataclasses import dataclass, field
from pathlib import Path

from PIL import Image, ImageDraw, ImageFilter

from app.core.image_validation import SUPPORTED_FORMATS, detect_format

FORMAT_CYCLE = ["JPEG", "PNG", "JPEG", "WEBP", "PNG", "TIFF", "JPEG", "GIF", "PNG", "BMP", "JPEG", "WEBP"]
SIZE_CYCLE = [(640, 480), (1024, 768), (320, 240), (1600, 1200), (512, 512), (800, 600), (2048, 1536), (256, 256)]
CONTENT_CYCLE = ["landscape", "texture", "shapes", "fractal", "document"]
QUICK_SIZES = [(160, 120), (200, 150), (128, 128)]


@dataclass
class SourceImage:
    name: str
    data: bytes
    format: str
    width: int
    height: int
    content: str
    role: str  # "registered" | "unregistered"
    has_metadata: bool = False
    notes: list[str] = field(default_factory=list)


def _noise(rng: random.Random, size: tuple[int, int], mode: str = "RGB", blur: float = 0.0) -> Image.Image:
    img = Image.frombytes(mode, size, rng.randbytes(size[0] * size[1] * len(mode)))
    return img.filter(ImageFilter.GaussianBlur(blur)) if blur else img


def _gradient(size: tuple[int, int], top: tuple[int, int, int], bottom: tuple[int, int, int]) -> Image.Image:
    w, h = size
    column = Image.new("RGB", (1, h))
    for y in range(h):
        t = y / max(1, h - 1)
        column.putpixel((0, y), tuple(int(top[i] + (bottom[i] - top[i]) * t) for i in range(3)))
    return column.resize(size)


def _landscape(rng: random.Random, size: tuple[int, int]) -> Image.Image:
    w, h = size
    img = _gradient(size, (rng.randint(60, 140), rng.randint(120, 190), 235), (235, 225, 210))
    ground = _gradient((w, h // 2), (rng.randint(40, 90), rng.randint(90, 140), 50), (40, 60, 30))
    texture = _noise(rng, (w, h // 2), blur=1.5)
    img.paste(Image.blend(ground, texture, 0.25), (0, h - h // 2))
    draw = ImageDraw.Draw(img)
    r = max(4, min(w, h) // 10)
    cx, cy = rng.randint(r, w - r), rng.randint(r, h // 3)
    draw.ellipse([cx - r, cy - r, cx + r, cy + r], fill=(255, 236, 170))
    img = img.filter(ImageFilter.GaussianBlur(0.8))
    return Image.blend(img, _noise(rng, size), 0.04)  # mild sensor-like noise


def _texture(rng: random.Random, size: tuple[int, int]) -> Image.Image:
    base = _noise(rng, size, blur=max(1.0, min(size) / 60))
    tint = Image.new("RGB", size, (rng.randint(80, 200), rng.randint(60, 160), rng.randint(40, 140)))
    return Image.blend(base, tint, 0.5)


def _shapes(rng: random.Random, size: tuple[int, int]) -> Image.Image:
    w, h = size
    img = _gradient(size, (rng.randint(0, 255), rng.randint(0, 255), rng.randint(0, 255)), (20, 20, 40))
    draw = ImageDraw.Draw(img)
    for _ in range(12):
        x0, y0 = rng.randint(0, w - 2), rng.randint(0, h - 2)
        x1, y1 = rng.randint(x0 + 1, w), rng.randint(y0 + 1, h)
        color = (rng.randint(0, 255), rng.randint(0, 255), rng.randint(0, 255))
        (draw.ellipse if rng.random() < 0.5 else draw.rectangle)([x0, y0, x1, y1], fill=color)
    return img


def _fractal(rng: random.Random, size: tuple[int, int]) -> Image.Image:
    cx, cy, span = rng.uniform(-0.8, -0.6), rng.uniform(0.3, 0.45), rng.uniform(0.05, 0.3)
    grey = Image.effect_mandelbrot(size, (cx - span, cy - span, cx + span, cy + span), 80)
    lut = [int(255 * (i / 255) ** 0.6) for i in range(256)]
    return Image.merge("RGB", (grey.point(lut), grey, grey.point(lambda v: 255 - v)))


def _document(rng: random.Random, size: tuple[int, int]) -> Image.Image:
    w, h = size
    img = Image.new("RGB", size, (247, 245, 240))
    draw = ImageDraw.Draw(img)
    line_h = max(4, h // 40)
    y = line_h * 2
    while y < h - line_h * 2:
        x = w // 12
        while x < w - w // 12:
            word = rng.randint(line_h, line_h * 5)
            draw.rectangle([x, y, min(x + word, w - w // 12), y + line_h // 2], fill=(30, 30, 35))
            x += word + line_h
        y += line_h * 2
    return Image.blend(img, _noise(rng, size), 0.03)


_GENERATORS = {"landscape": _landscape, "texture": _texture, "shapes": _shapes, "fractal": _fractal, "document": _document}


def _encode(img: Image.Image, fmt: str, rng: random.Random, index: int) -> tuple[bytes, bool]:
    buf = io.BytesIO()
    kwargs: dict = {}
    has_metadata = fmt in ("JPEG", "PNG", "WEBP", "TIFF")
    if has_metadata:
        exif = Image.Exif()
        exif[0x013B] = f"Photographer {index:03d}"  # Artist
        exif[0x010E] = f"Evaluation image {index:03d}"  # ImageDescription
        exif[0x0131] = "image-integrity evaluation"  # Software
        exif[0x0132] = f"2025:{1 + index % 12:02d}:{1 + index % 28:02d} 12:00:00"  # DateTime
        kwargs["exif"] = exif
    if fmt == "JPEG":
        kwargs["quality"] = rng.choice([85, 90, 95])
    elif fmt == "WEBP":
        kwargs["quality"] = 90
    elif fmt == "GIF":
        img = img.convert("P", palette=Image.Palette.ADAPTIVE)
    elif fmt == "TIFF":
        kwargs["compression"] = "tiff_lzw"
    img.save(buf, format=fmt, **kwargs)
    return buf.getvalue(), has_metadata


def generate(seed: int, registered: int, unregistered: int, *, quick: bool = False) -> list[SourceImage]:
    """Generate ``registered`` + ``unregistered`` distinct images deterministically from ``seed``."""
    images: list[SourceImage] = []
    sizes = QUICK_SIZES if quick else SIZE_CYCLE
    for index in range(registered + unregistered):
        rng = random.Random(seed * 1000 + index)
        fmt = FORMAT_CYCLE[index % len(FORMAT_CYCLE)]
        size = sizes[index % len(sizes)]
        content = CONTENT_CYCLE[index % len(CONTENT_CYCLE)]
        data, has_metadata = _encode(_GENERATORS[content](rng, size), fmt, rng, index)
        role = "registered" if index < registered else "unregistered"
        images.append(
            SourceImage(
                name=f"eval-{index:03d}-{content}.{SUPPORTED_FORMATS[fmt].extension}",
                data=data, format=fmt, width=size[0], height=size[1], content=content, role=role,
                has_metadata=has_metadata,
            )
        )
    return images


def load_directory(directory: Path, unregistered_fraction: float = 0.25, seed: int = 0) -> list[SourceImage]:
    """Use the user's own images (supported formats only). A fixed fraction is held out as unregistered."""
    files = sorted(p for p in directory.iterdir() if p.is_file())
    images: list[SourceImage] = []
    for path in files:
        data = path.read_bytes()
        fmt = detect_format(data[:64])
        if fmt is None:
            continue
        try:
            with Image.open(io.BytesIO(data), formats=list(SUPPORTED_FORMATS)) as img:
                width, height = img.size
                has_metadata = bool(img.getexif()) or any(isinstance(v, str) for v in img.info.values())
        except Exception:  # noqa: BLE001 - skip files Pillow cannot read
            continue
        images.append(SourceImage(path.name, data, fmt.name, width, height, "user", "registered", has_metadata))
    random.Random(seed).shuffle(images)
    held_out = max(1, int(len(images) * unregistered_fraction)) if len(images) > 1 else 0
    for img in images[:held_out]:
        img.role = "unregistered"
    return images
