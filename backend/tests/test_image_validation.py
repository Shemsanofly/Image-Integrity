import struct
import sys
import zlib

import pytest

from app.core.errors import InvalidImageError, UnsupportedFormatError
from app.core.image_validation import DecodeLimits, detect_format, validate_image_file
from tests.conftest import make_image_bytes

LIMITS = DecodeLimits(max_pixels=4_000_000, timeout_seconds=20, memory_limit_mb=1024, cpu_limit_seconds=10)


def _validate(tmp_path, data: bytes, limits: DecodeLimits = LIMITS):
    path = tmp_path / "upload.bin"
    path.write_bytes(data)
    return validate_image_file(path, data[:64], limits)


def _png_header_only(width: int, height: int) -> bytes:
    """A syntactically valid PNG whose IHDR declares huge dimensions (decompression-bomb shape)."""

    def chunk(kind: bytes, payload: bytes) -> bytes:
        return struct.pack(">I", len(payload)) + kind + payload + struct.pack(">I", zlib.crc32(kind + payload))

    ihdr = struct.pack(">IIBBBBB", width, height, 8, 2, 0, 0, 0)
    idat = zlib.compress(b"\x00" * 10)
    return b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", ihdr) + chunk(b"IDAT", idat) + chunk(b"IEND", b"")


@pytest.mark.parametrize(
    ("fmt", "expected"),
    [("PNG", "PNG"), ("JPEG", "JPEG"), ("GIF", "GIF"), ("WEBP", "WEBP"), ("BMP", "BMP"), ("TIFF", "TIFF")],
)
def test_supported_formats_detected_and_decoded(tmp_path, fmt, expected):
    data = make_image_bytes(fmt, size=(40, 30))
    assert detect_format(data[:64]).name == expected
    info = _validate(tmp_path, data)
    assert info.format.name == expected
    assert (info.width, info.height) == (40, 30)


def test_format_is_detected_from_content_not_extension(tmp_path):
    png = make_image_bytes("PNG")
    path = tmp_path / "looks_like.jpg"  # misleading extension
    path.write_bytes(png)
    info = validate_image_file(path, png[:64], LIMITS)
    assert info.format.name == "PNG"


@pytest.mark.parametrize(
    "data",
    [
        b'<?xml version="1.0"?><svg xmlns="http://www.w3.org/2000/svg"><script>alert(1)</script></svg>',
        b"<svg onload=alert(1)></svg>",
        b"%!PS-Adobe-3.0 EPSF-3.0\n",  # EPS would invoke Ghostscript in Pillow
        b"MZ\x90\x00" + b"\x00" * 100,  # Windows executable
        b"",
        b"just some text",
    ],
)
def test_non_image_content_rejected(tmp_path, data):
    with pytest.raises(UnsupportedFormatError):
        _validate(tmp_path, data)


def test_truncated_png_rejected(tmp_path):
    data = make_image_bytes("PNG", size=(200, 200))
    with pytest.raises(InvalidImageError):
        _validate(tmp_path, data[: len(data) // 2])


def test_corrupted_png_crc_rejected(tmp_path):
    data = bytearray(make_image_bytes("PNG", size=(50, 50)))
    data[40] ^= 0xFF  # inside a chunk -> CRC mismatch
    with pytest.raises(InvalidImageError):
        _validate(tmp_path, bytes(data))


def test_magic_only_garbage_rejected(tmp_path):
    with pytest.raises(InvalidImageError) as exc:
        _validate(tmp_path, b"\xff\xd8\xff\xe0" + b"\x00" * 200)
    assert exc.value.details["detected_format"] == "JPEG"


def test_decompression_bomb_rejected(tmp_path):
    with pytest.raises(InvalidImageError) as exc:
        _validate(tmp_path, _png_header_only(30_000, 30_000))
    assert exc.value.details["reason"] == "decompression_bomb"


def test_signature_and_decoded_format_mismatch_rejected(tmp_path):
    # GIF magic followed by a PNG body: magic says GIF, Pillow (given the allow-list) cannot agree.
    data = b"GIF89a" + make_image_bytes("PNG")
    with pytest.raises(InvalidImageError):
        _validate(tmp_path, data)


def test_decoder_timeout_is_handled(tmp_path):
    data = make_image_bytes("PNG")
    tiny = DecodeLimits(max_pixels=4_000_000, timeout_seconds=0.001, memory_limit_mb=1024, cpu_limit_seconds=10)
    with pytest.raises(InvalidImageError) as exc:
        _validate(tmp_path, data, tiny)
    assert exc.value.details["reason"] == "timeout"


@pytest.mark.skipif(sys.platform == "win32", reason="RLIMIT_AS is POSIX-only")
def test_decoder_memory_limit_contains_large_decode(tmp_path):
    import io

    from PIL import Image

    buf = io.BytesIO()
    Image.new("RGB", (3000, 3000), (1, 2, 3)).save(buf, format="PNG")  # ~27 MB decoded, tiny file
    tight = DecodeLimits(max_pixels=50_000_000, timeout_seconds=20, memory_limit_mb=60, cpu_limit_seconds=10)
    with pytest.raises(InvalidImageError) as exc:
        _validate(tmp_path, buf.getvalue(), tight)
    assert exc.value.details["reason"] == "resource_limit"
    # The same file decodes fine under the normal limit: the failure is the limit, not the file.
    assert _validate(tmp_path, buf.getvalue(), DecodeLimits(50_000_000, 20, 1024, 10)).width == 3000
