"""Unit tests for the offensive engine: each operation does exactly what it claims, on in-memory copies."""

from __future__ import annotations

import io
import struct
import zlib
from datetime import UTC, datetime

import pytest
from PIL import Image

from app.core.hashing import sha256_bytes
from app.core.image_validation import SUPPORTED_FORMATS
from app.offensive import CATEGORIES, OPERATIONS, binary, compression, containers, geometric, metadata, pixel
from app.offensive.base import AttackContext, AttackPreconditionError, SourceImage
from app.offensive.exiftool import find_exiftool
from app.offensive.replacement import ReplaceParams, replace
from tests.conftest import make_image_bytes

needs_exiftool = pytest.mark.skipif(find_exiftool() is None, reason="ExifTool not installed")


def source(data: bytes, image_id: str = "11111111-1111-4111-8111-111111111111") -> SourceImage:
    with Image.open(io.BytesIO(data)) as img:
        fmt, (w, h) = img.format, img.size
    return SourceImage(image_id, data, SUPPORTED_FORMATS[fmt], w, h, sha256_bytes(data))


def ctx(data: bytes, tmp_path, **kw) -> AttackContext:
    return AttackContext(source=source(data), max_pixels=4_000_000, tmp_dir=tmp_path,
                         exiftool_path=kw.pop("exiftool_path", find_exiftool()), **kw)


def decode(data: bytes) -> Image.Image:
    img = Image.open(io.BytesIO(data))
    img.load()
    return img


def pixels(data: bytes) -> bytes:
    return decode(data).convert("RGB").tobytes()


@pytest.fixture
def png() -> bytes:
    return make_image_bytes("PNG", size=(40, 30))


@pytest.fixture
def jpeg_exif() -> bytes:
    return make_image_bytes("JPEG", size=(40, 30), exif={0x010E: "Original description", 0x013B: "Alice"})


def test_catalogue_covers_all_six_categories():
    assert set(CATEGORIES) == {"pixel", "transform", "replace", "metadata", "compression", "binary"}
    assert {cat for cat, _ in OPERATIONS} == set(CATEGORIES)
    assert len(OPERATIONS) == 20


# --- pixel ----------------------------------------------------------------------------------------------------


def test_set_pixels_changes_exactly_those_pixels(png, tmp_path):
    out = pixel.set_pixels(ctx(png, tmp_path), pixel.SetPixelsParams(pixels=[{"x": 3, "y": 4, "color": [1, 2, 3]}]))
    before, after = decode(png).convert("RGB"), decode(out.data).convert("RGB")
    assert after.getpixel((3, 4)) == (1, 2, 3)
    diff = [(x, y) for x in range(40) for y in range(30) if before.getpixel((x, y)) != after.getpixel((x, y))]
    assert diff == [(3, 4)]
    assert out.format.name == "PNG"


def test_set_pixels_outside_image_is_precondition_failure(png, tmp_path):
    with pytest.raises(AttackPreconditionError):
        pixel.set_pixels(ctx(png, tmp_path), pixel.SetPixelsParams(pixels=[{"x": 40, "y": 0, "color": [0, 0, 0]}]))


def test_rectangle_and_circle_draw_fill_colour(png, tmp_path):
    rect = pixel.draw_rectangle(ctx(png, tmp_path), pixel.RectangleParams(x=5, y=5, width=10, height=10, color=[0, 255, 0]))
    assert decode(rect.data).convert("RGB").getpixel((9, 9)) == (0, 255, 0)
    circ = pixel.draw_circle(ctx(png, tmp_path), pixel.CircleParams(center_x=20, center_y=15, radius=5, color=[0, 0, 255]))
    assert decode(circ.data).convert("RGB").getpixel((20, 15)) == (0, 0, 255)


def _mean(data: bytes) -> float:
    raw = pixels(data)
    return sum(raw) / len(raw)


def test_brightness_contrast_saturation(png, tmp_path):
    op = OPERATIONS[("pixel", "adjust_brightness")]
    brighter = op.func(ctx(png, tmp_path), pixel.FactorParams(factor=1.5))
    assert _mean(brighter.data) > _mean(png)
    grey = OPERATIONS[("pixel", "adjust_saturation")].func(ctx(png, tmp_path), pixel.FactorParams(factor=0))
    raw = decode(grey.data).convert("RGB").tobytes()
    assert all(raw[i] == raw[i + 1] == raw[i + 2] for i in range(0, len(raw), 3))
    flat = OPERATIONS[("pixel", "adjust_contrast")].func(ctx(png, tmp_path), pixel.FactorParams(factor=0))
    raw = decode(flat.data).convert("RGB").tobytes()
    assert len({raw[i : i + 3] for i in range(0, len(raw), 3)}) == 1


def test_factor_one_png_keeps_pixels_but_changes_nothing_visible(png, tmp_path):
    out = OPERATIONS[("pixel", "adjust_brightness")].func(ctx(png, tmp_path), pixel.FactorParams(factor=1.0))
    assert pixels(out.data) == pixels(png)


def test_alpha_channel_preserved_by_enhancement(tmp_path):
    img = Image.new("RGBA", (10, 10), (100, 100, 100, 77))
    buf = io.BytesIO()
    img.save(buf, "PNG")
    out = OPERATIONS[("pixel", "adjust_brightness")].func(ctx(buf.getvalue(), tmp_path), pixel.FactorParams(factor=2))
    assert decode(out.data).getpixel((0, 0)) == (200, 200, 200, 77)


def test_noise_is_reproducible_and_bounded(png, tmp_path):
    p = pixel.NoiseParams(noise_type="uniform", amplitude=10, seed=1234)
    a = pixel.add_noise(ctx(png, tmp_path), p)
    b = pixel.add_noise(ctx(png, tmp_path), p)
    c = pixel.add_noise(ctx(png, tmp_path), pixel.NoiseParams(noise_type="uniform", amplitude=10, seed=99))
    assert a.data == b.data != c.data
    assert max(abs(x - y) for x, y in zip(pixels(a.data), pixels(png), strict=True)) <= 10
    assert pixels(a.data) != pixels(png)


def test_noise_generates_and_records_seed(png, tmp_path):
    out = pixel.add_noise(ctx(png, tmp_path), pixel.NoiseParams(noise_type="salt_pepper", density=0.2))
    seed = out.effective_parameters["seed"]
    assert isinstance(seed, int) and out.details["seed"] == seed
    again = pixel.add_noise(ctx(png, tmp_path), pixel.NoiseParams(noise_type="salt_pepper", density=0.2, seed=seed))
    assert again.data == out.data


def test_noise_parameter_validation():
    with pytest.raises(ValueError):
        pixel.NoiseParams(noise_type="uniform", density=0.1)
    with pytest.raises(ValueError):
        pixel.NoiseParams(noise_type="salt_pepper", amplitude=5)
    with pytest.raises(ValueError):
        pixel.NoiseParams(amplitude=500)


def test_reencoding_preserves_exif_for_jpeg(jpeg_exif, tmp_path):
    out = pixel.draw_rectangle(ctx(jpeg_exif, tmp_path), pixel.RectangleParams(x=0, y=0, width=5, height=5))
    assert decode(out.data).getexif()[0x013B] == "Alice"
    assert "exif" in out.details["preserved_metadata"]


# --- geometric ------------------------------------------------------------------------------------------------


def test_crop_resize_rotate_dimensions(png, tmp_path):
    assert decode(geometric.crop(ctx(png, tmp_path), geometric.CropParams(x=5, y=5, width=10, height=8)).data).size == (10, 8)
    assert decode(geometric.resize(ctx(png, tmp_path), geometric.ResizeParams(scale=0.5)).data).size == (20, 15)
    assert decode(geometric.resize(ctx(png, tmp_path), geometric.ResizeParams(width=7, height=9)).data).size == (7, 9)
    r90 = geometric.rotate(ctx(png, tmp_path), geometric.RotateParams(angle=90))
    assert decode(r90.data).size == (30, 40) and r90.details["method"] == "transpose"
    r33 = geometric.rotate(ctx(png, tmp_path), geometric.RotateParams(angle=33))
    assert decode(r33.data).size[0] > 40 and r33.details["method"] == "resample"


def test_rotate_90_is_exact_pixel_permutation(png, tmp_path):
    out = geometric.rotate(ctx(png, tmp_path), geometric.RotateParams(angle=90))
    expected = decode(png).convert("RGB").transpose(Image.Transpose.ROTATE_90)
    assert decode(out.data).convert("RGB").tobytes() == expected.tobytes()


def test_flips_mirror_pixels(png, tmp_path):
    src = decode(png).convert("RGB")
    h = decode(OPERATIONS[("transform", "flip_horizontal")].func(ctx(png, tmp_path), geometric.FlipParams()).data)
    v = decode(OPERATIONS[("transform", "flip_vertical")].func(ctx(png, tmp_path), geometric.FlipParams()).data)
    assert h.convert("RGB").getpixel((0, 0)) == src.getpixel((39, 0))
    assert v.convert("RGB").getpixel((0, 0)) == src.getpixel((0, 29))


@pytest.mark.parametrize(
    ("func", "params"),
    [
        (geometric.crop, geometric.CropParams(x=30, y=0, width=20, height=5)),
        (geometric.crop, geometric.CropParams(x=0, y=0, width=40, height=30)),
        (geometric.resize, geometric.ResizeParams(width=40, height=30)),
        (geometric.resize, geometric.ResizeParams(width=10_000, height=10_000)),
        (geometric.rotate, geometric.RotateParams(angle=360)),
    ],
)
def test_geometric_preconditions(png, tmp_path, func, params):
    with pytest.raises(AttackPreconditionError):
        func(ctx(png, tmp_path), params)


def test_resize_parameter_validation():
    with pytest.raises(ValueError):
        geometric.ResizeParams()
    with pytest.raises(ValueError):
        geometric.ResizeParams(width=10)
    with pytest.raises(ValueError):
        geometric.ResizeParams(width=10, height=10, scale=2)


# --- replacement ----------------------------------------------------------------------------------------------


def test_replace_outputs_replacement_bytes(png, jpeg_exif, tmp_path):
    other = SourceImage("22222222-2222-4222-8222-222222222222", jpeg_exif, SUPPORTED_FORMATS["JPEG"], 40, 30,
                        sha256_bytes(jpeg_exif))
    out = replace(ctx(png, tmp_path, replacement=other), ReplaceParams(replacement_image_id=other.image_id))
    assert out.data == jpeg_exif and out.format.name == "JPEG"
    with pytest.raises(AttackPreconditionError):
        same = source(png)
        replace(ctx(png, tmp_path, replacement=same), ReplaceParams(replacement_image_id=same.image_id))


# --- metadata -------------------------------------------------------------------------------------------------


def test_jpeg_container_round_trip_is_byte_identical(jpeg_exif):
    assert containers.parse_jpeg(jpeg_exif).to_bytes() == jpeg_exif


def test_jpeg_set_fields_is_lossless_and_readable(jpeg_exif, tmp_path):
    p = metadata.SetFieldsParams(description="Tampered", artist="Mallory", copyright="Nobody", software="Lab",
                                 datetime=datetime(2001, 2, 3, 4, 5, 6, tzinfo=UTC),
                                 datetime_original=datetime(1999, 12, 31, 23, 59, 59))
    out = metadata.set_fields(ctx(jpeg_exif, tmp_path), p)
    assert out.data != jpeg_exif
    assert pixels(out.data) == pixels(jpeg_exif)  # pixel data untouched
    # Entropy-coded scan data is byte-identical, i.e. no re-encoding happened
    assert containers.parse_jpeg(out.data).tail == containers.parse_jpeg(jpeg_exif).tail
    exif = decode(out.data).getexif()
    assert exif[metadata.TAG_IMAGE_DESCRIPTION] == "Tampered"
    assert exif[metadata.TAG_ARTIST] == "Mallory"
    assert exif[metadata.TAG_COPYRIGHT] == "Nobody"
    assert exif[metadata.TAG_DATETIME] == "2001:02:03 04:05:06"
    assert exif.get_ifd(metadata.TAG_EXIF_IFD)[metadata.TAG_DATETIME_ORIGINAL] == "1999:12:31 23:59:59"
    assert out.details["exif_block"] == "replaced"


def test_jpeg_set_fields_inserts_exif_when_absent(tmp_path):
    plain = make_image_bytes("JPEG")
    out = metadata.set_fields(ctx(plain, tmp_path), metadata.SetFieldsParams(artist="Eve"))
    assert decode(out.data).getexif()[metadata.TAG_ARTIST] == "Eve"
    assert out.details["exif_block"] == "inserted"
    assert pixels(out.data) == pixels(plain)


def test_jpeg_remove_metadata_lossless(jpeg_exif, tmp_path):
    out = metadata.remove_metadata(ctx(jpeg_exif, tmp_path), metadata.RemoveMetadataParams())
    assert "APP1 (EXIF)" in out.details["removed"]
    assert not decode(out.data).getexif()
    assert pixels(out.data) == pixels(jpeg_exif)


def test_remove_metadata_without_metadata_is_identical(tmp_path):
    plain = make_image_bytes("JPEG")
    out = metadata.remove_metadata(ctx(plain, tmp_path), metadata.RemoveMetadataParams())
    assert out.data == plain and out.details["removed"] == []


def _png_chunks(data: bytes) -> list[bytes]:
    return [c.type for c in containers.parse_png(data)]


def test_png_set_fields_writes_text_and_time(png, tmp_path):
    p = metadata.SetFieldsParams(description="Edited", artist="Mallory", datetime=datetime(2020, 5, 6, 7, 8, 9, tzinfo=UTC))
    out = metadata.set_fields(ctx(png, tmp_path), p)
    img = decode(out.data)
    assert img.info["Description"] == "Edited" and img.info["Author"] == "Mallory"
    time_chunk = next(c for c in containers.parse_png(out.data) if c.type == b"tIME")
    assert struct.unpack(">HBBBBB", time_chunk.data) == (2020, 5, 6, 7, 8, 9)
    assert pixels(out.data) == pixels(png)
    # Valid CRCs everywhere
    for c in containers.parse_png(out.data):
        assert c.to_bytes()[-4:] == struct.pack(">I", zlib.crc32(c.type + c.data) & 0xFFFFFFFF)


def test_png_set_fields_replaces_existing_keyword(png, tmp_path):
    first = metadata.set_fields(ctx(png, tmp_path), metadata.SetFieldsParams(description="one"))
    second = metadata.set_fields(ctx(first.data, tmp_path), metadata.SetFieldsParams(description="two"))
    texts = [c for c in containers.parse_png(second.data) if c.keyword == b"Description"]
    assert len(texts) == 1 and decode(second.data).info["Description"] == "two"


def test_png_remove_metadata(png, tmp_path):
    tagged = metadata.set_fields(ctx(png, tmp_path), metadata.SetFieldsParams(artist="x", datetime=datetime.now(UTC)))
    out = metadata.remove_metadata(ctx(tagged.data, tmp_path), metadata.RemoveMetadataParams())
    assert b"tEXt" not in _png_chunks(out.data) and b"tIME" not in _png_chunks(out.data)
    assert pixels(out.data) == pixels(png)


def test_metadata_value_validation():
    with pytest.raises(ValueError):
        metadata.SetFieldsParams()
    with pytest.raises(ValueError):
        metadata.SetFieldsParams(artist="bad\nnewline")
    with pytest.raises(ValueError):
        metadata.SetFieldsParams(artist="é non-ascii")


@pytest.mark.parametrize("fmt", ["GIF", "BMP"])
def test_metadata_unsupported_formats(tmp_path, fmt):
    data = make_image_bytes(fmt)
    with pytest.raises(AttackPreconditionError):
        metadata.set_fields(ctx(data, tmp_path), metadata.SetFieldsParams(artist="x"))
    with pytest.raises(AttackPreconditionError):
        metadata.remove_metadata(ctx(data, tmp_path), metadata.RemoveMetadataParams())


def test_webp_metadata_without_exiftool_fails_gracefully(tmp_path):
    data = make_image_bytes("WEBP")
    with pytest.raises(AttackPreconditionError, match="requires ExifTool"):
        metadata.set_fields(ctx(data, tmp_path, exiftool_path=None), metadata.SetFieldsParams(artist="x"))


@needs_exiftool
@pytest.mark.parametrize("fmt", ["WEBP", "TIFF"])
def test_exiftool_set_and_remove(tmp_path, fmt):
    data = make_image_bytes(fmt)
    out = metadata.set_fields(ctx(data, tmp_path), metadata.SetFieldsParams(artist="Mallory", description="via exiftool"))
    assert out.details["method"] == "ExifTool"
    assert decode(out.data).getexif()[metadata.TAG_ARTIST] == "Mallory"
    assert pixels(out.data) == pixels(data)
    removed = metadata.remove_metadata(ctx(out.data, tmp_path), metadata.RemoveMetadataParams())
    assert metadata.TAG_ARTIST not in decode(removed.data).getexif()
    assert list(tmp_path.iterdir()) == []  # temporary copies cleaned up


# --- compression ----------------------------------------------------------------------------------------------


def test_jpeg_recompress_changes_bytes_keeps_exif(jpeg_exif, tmp_path):
    out = compression.jpeg_recompress(ctx(jpeg_exif, tmp_path), compression.RecompressParams(quality=30))
    assert out.data != jpeg_exif and out.format.name == "JPEG"
    assert decode(out.data).getexif()[0x013B] == "Alice"
    stripped = compression.jpeg_recompress(ctx(jpeg_exif, tmp_path),
                                           compression.RecompressParams(quality=30, preserve_metadata=False))
    assert not decode(stripped.data).getexif()


def test_recompress_requires_jpeg(png, tmp_path):
    with pytest.raises(AttackPreconditionError):
        compression.jpeg_recompress(ctx(png, tmp_path), compression.RecompressParams())


def test_png_to_jpeg_and_back(png, tmp_path):
    to_jpeg = compression.convert_format(ctx(png, tmp_path), compression.ConvertParams(target_format="JPEG"))
    assert decode(to_jpeg.data).format == "JPEG"
    to_png = compression.convert_format(ctx(to_jpeg.data, tmp_path), compression.ConvertParams(target_format="PNG"))
    assert decode(to_png.data).format == "PNG"
    # JPEG -> PNG is lossless from the JPEG's decoded pixels
    assert pixels(to_png.data) == pixels(to_jpeg.data)


def test_rgba_png_to_jpeg_flattens_alpha(tmp_path):
    buf = io.BytesIO()
    Image.new("RGBA", (8, 8), (0, 0, 0, 0)).save(buf, "PNG")
    out = compression.convert_format(ctx(buf.getvalue(), tmp_path),
                                     compression.ConvertParams(target_format="JPEG", background=[255, 255, 255]))
    r, g, b = decode(out.data).getpixel((4, 4))
    assert min(r, g, b) > 245


@pytest.mark.parametrize("target", ["WEBP", "BMP", "TIFF", "GIF"])
def test_convert_to_each_format(png, tmp_path, target):
    out = compression.convert_format(ctx(png, tmp_path), compression.ConvertParams(target_format=target))
    assert decode(out.data).format == target


def test_convert_same_format_rejected(png, tmp_path):
    with pytest.raises(AttackPreconditionError):
        compression.convert_format(ctx(png, tmp_path), compression.ConvertParams(target_format="PNG"))


# --- binary ---------------------------------------------------------------------------------------------------


def test_modify_byte_xor_and_set(png, tmp_path):
    out = binary.modify_byte(ctx(png, tmp_path), binary.ModifyByteParams(offset=100, mode="xor", value=0xFF))
    diff = [i for i, (a, b) in enumerate(zip(png, out.data, strict=True)) if a != b]
    assert diff == [100] and out.data[100] == png[100] ^ 0xFF
    same = binary.modify_byte(ctx(png, tmp_path), binary.ModifyByteParams(offset=0, mode="set", value=png[0]))
    assert same.data == png and "unchanged" in same.details["note"]


def test_modify_byte_bounds(png, tmp_path):
    with pytest.raises(AttackPreconditionError):
        binary.modify_byte(ctx(png, tmp_path), binary.ModifyByteParams(offset=len(png)))
    with pytest.raises(ValueError):
        binary.ModifyByteParams(offset=0, mode="xor", value=0)


def test_truncate(png, tmp_path):
    out = binary.truncate(ctx(png, tmp_path), binary.TruncateParams(keep_bytes=50))
    assert out.data == png[:50]
    half = binary.truncate(ctx(png, tmp_path), binary.TruncateParams(keep_fraction=0.5))
    assert len(half.data) == len(png) // 2
    with pytest.raises(AttackPreconditionError):
        binary.truncate(ctx(png, tmp_path), binary.TruncateParams(keep_bytes=len(png)))
    with pytest.raises(ValueError):
        binary.TruncateParams(keep_bytes=5, keep_fraction=0.5)


def test_corrupt_changes_exact_count_in_region_and_is_reproducible(png, tmp_path):
    p = binary.CorruptParams(byte_count=25, start_fraction=0.2, end_fraction=0.8, seed=7)
    out = binary.corrupt(ctx(png, tmp_path), p)
    diff = [i for i, (a, b) in enumerate(zip(png, out.data, strict=True)) if a != b]
    assert len(diff) == 25
    start, end = out.details["region"]
    assert all(start <= i < end for i in diff)
    assert binary.corrupt(ctx(png, tmp_path), p).data == out.data
    with pytest.raises(AttackPreconditionError):
        binary.corrupt(ctx(png, tmp_path), binary.CorruptParams(byte_count=100_000))


def test_operations_never_mutate_source_bytes(png, tmp_path):
    original = bytes(png)
    c = ctx(png, tmp_path)
    for (cat, name), op in OPERATIONS.items():
        if cat in ("replace", "metadata") or name in ("jpeg_recompress",):
            continue
        params = {
            "set_pixels": {"pixels": [{"x": 0, "y": 0, "color": [0, 0, 0]}]},
            "draw_rectangle": {"x": 0, "y": 0, "width": 3, "height": 3},
            "draw_circle": {"center_x": 5, "center_y": 5, "radius": 2},
            "adjust_brightness": {"factor": 1.2}, "adjust_contrast": {"factor": 1.2},
            "adjust_saturation": {"factor": 1.2}, "add_noise": {"seed": 1},
            "crop": {"x": 0, "y": 0, "width": 5, "height": 5}, "resize": {"scale": 2},
            "rotate": {"angle": 45}, "convert_format": {"target_format": "JPEG"},
            "modify_byte": {"offset": 10}, "truncate": {"keep_bytes": 10}, "corrupt": {"seed": 1},
        }.get(name, {})
        op.func(c, op.params_model.model_validate(params))
        assert c.source.data == original, name
