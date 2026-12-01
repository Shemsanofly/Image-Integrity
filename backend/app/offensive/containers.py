"""Minimal, lossless JPEG-segment and PNG-chunk editing.

Metadata attacks must change *only* metadata. Re-saving through an image library would also re-encode
the pixel data, mixing two kinds of change. These helpers split a file into its container structures,
let the caller replace or remove metadata blocks, and reassemble everything else byte-for-byte.
"""

from __future__ import annotations

import struct
import zlib
from dataclasses import dataclass

from app.offensive.base import AttackPreconditionError

# --- JPEG ---------------------------------------------------------------------------------------------------

SOI = b"\xff\xd8"
_STANDALONE = set(range(0xD0, 0xD8)) | {0x01}  # RSTn, TEM: markers without a length field
SOS = 0xDA
EOI = 0xD9
APP0, APP1, APP2, APP14, COM = 0xE0, 0xE1, 0xE2, 0xEE, 0xFE
EXIF_HEADER = b"Exif\x00\x00"
ICC_HEADER = b"ICC_PROFILE\x00"
MAX_SEGMENT_PAYLOAD = 65533


@dataclass
class JpegSegment:
    marker: int
    payload: bytes  # without the 2-byte length

    def to_bytes(self) -> bytes:
        if self.marker in _STANDALONE:
            return bytes((0xFF, self.marker))
        if len(self.payload) > MAX_SEGMENT_PAYLOAD:
            raise AttackPreconditionError("JPEG segment payload exceeds 65533 bytes.")
        return bytes((0xFF, self.marker)) + struct.pack(">H", len(self.payload) + 2) + self.payload


@dataclass
class JpegFile:
    segments: list[JpegSegment]  # header segments up to and including SOS
    tail: bytes  # entropy-coded data after SOS through EOI and any trailing bytes

    def to_bytes(self) -> bytes:
        return SOI + b"".join(s.to_bytes() for s in self.segments) + self.tail


def parse_jpeg(data: bytes) -> JpegFile:
    if not data.startswith(SOI):
        raise AttackPreconditionError("Not a JPEG file (missing SOI marker).")
    i, n = 2, len(data)
    segments: list[JpegSegment] = []
    while i < n:
        if data[i] != 0xFF:
            raise AttackPreconditionError("Malformed JPEG header (expected a marker).")
        while i + 1 < n and data[i + 1] == 0xFF:  # fill bytes
            i += 1
        if i + 1 >= n:
            break
        marker = data[i + 1]
        i += 2
        if marker == EOI:
            return JpegFile(segments, b"\xff\xd9" + data[i:])
        if marker in _STANDALONE:
            segments.append(JpegSegment(marker, b""))
            continue
        if i + 2 > n:
            break
        (length,) = struct.unpack(">H", data[i : i + 2])
        if length < 2 or i + length > n:
            raise AttackPreconditionError("Malformed JPEG segment length.")
        segments.append(JpegSegment(marker, data[i + 2 : i + length]))
        i += length
        if marker == SOS:
            return JpegFile(segments, data[i:])
    raise AttackPreconditionError("Malformed JPEG (no start-of-scan marker).")


def is_exif_segment(seg: JpegSegment) -> bool:
    return seg.marker == APP1 and seg.payload.startswith(EXIF_HEADER)


def segment_label(seg: JpegSegment) -> str:
    if seg.marker == COM:
        return "COM (comment)"
    if seg.marker == APP1:
        if seg.payload.startswith(EXIF_HEADER):
            return "APP1 (EXIF)"
        if seg.payload.startswith(b"http://ns.adobe.com/xap/1.0/"):
            return "APP1 (XMP)"
    if seg.marker == APP2 and seg.payload.startswith(ICC_HEADER):
        return "APP2 (ICC profile)"
    if seg.marker == 0xED:
        return "APP13 (Photoshop/IPTC)"
    if 0xE0 <= seg.marker <= 0xEF:
        return f"APP{seg.marker - 0xE0}"
    return f"0x{seg.marker:02X}"


def is_removable_metadata(seg: JpegSegment, keep_icc: bool) -> bool:
    """APPn/COM segments that carry metadata. APP0 (JFIF) and APP14 (Adobe colour transform) are kept
    because they affect how the image is decoded."""
    if seg.marker == COM:
        return True
    if not (0xE0 <= seg.marker <= 0xEF) or seg.marker in (APP0, APP14):
        return False
    if seg.marker == APP2 and seg.payload.startswith(ICC_HEADER):
        return not keep_icc
    return True


def insert_after_app0(segments: list[JpegSegment], new: JpegSegment) -> list[JpegSegment]:
    index = 1 if segments and segments[0].marker == APP0 else 0
    return segments[:index] + [new] + segments[index:]


# --- PNG ----------------------------------------------------------------------------------------------------

PNG_SIGNATURE = b"\x89PNG\r\n\x1a\n"
TEXT_CHUNKS = {b"tEXt", b"zTXt", b"iTXt"}


@dataclass
class PngChunk:
    type: bytes
    data: bytes

    def to_bytes(self) -> bytes:
        crc = zlib.crc32(self.type + self.data) & 0xFFFFFFFF
        return struct.pack(">I", len(self.data)) + self.type + self.data + struct.pack(">I", crc)

    @property
    def keyword(self) -> bytes | None:
        if self.type in TEXT_CHUNKS:
            return self.data.split(b"\x00", 1)[0]
        return None


def parse_png(data: bytes) -> list[PngChunk]:
    if not data.startswith(PNG_SIGNATURE):
        raise AttackPreconditionError("Not a PNG file.")
    i, n = len(PNG_SIGNATURE), len(data)
    chunks: list[PngChunk] = []
    while i + 12 <= n:
        (length,) = struct.unpack(">I", data[i : i + 4])
        ctype = data[i + 4 : i + 8]
        end = i + 12 + length
        if end > n:
            raise AttackPreconditionError("Malformed PNG chunk length.")
        chunks.append(PngChunk(ctype, data[i + 8 : i + 8 + length]))
        i = end
        if ctype == b"IEND":
            break
    if not chunks or chunks[0].type != b"IHDR" or chunks[-1].type != b"IEND":
        raise AttackPreconditionError("Malformed PNG structure.")
    return chunks


def build_png(chunks: list[PngChunk]) -> bytes:
    return PNG_SIGNATURE + b"".join(c.to_bytes() for c in chunks)


def insert_before_idat(chunks: list[PngChunk], new: list[PngChunk]) -> list[PngChunk]:
    index = next(i for i, c in enumerate(chunks) if c.type in (b"IDAT", b"IEND"))
    return chunks[:index] + new + chunks[index:]
