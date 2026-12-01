"""Attack category 4: metadata manipulation.

JPEG and PNG are edited **losslessly** at the container level (pixel data is copied byte-for-byte), so the
experiment isolates a metadata-only change. WebP and TIFF use ExifTool when installed. GIF and BMP have no
standard EXIF container, so these operations fail for them with an explanatory message.

Field mapping (specification wording -> parameter):
* "modify image descriptions"         -> ``description``  (EXIF ImageDescription / PNG "Description")
* "change author or creator fields"   -> ``artist``       (EXIF Artist / PNG "Author"), ``copyright``
* "change supported EXIF metadata"    -> ``software`` plus all of the above
* "modify available timestamps"       -> ``datetime`` (EXIF DateTime / PNG tIME), ``datetime_original``
                                         (EXIF DateTimeOriginal / PNG "Creation Time")
* "remove available metadata"         -> operation ``remove_metadata``
"""

from __future__ import annotations

import struct
from datetime import UTC
from datetime import datetime as DateTime
from typing import Annotated

from PIL import Image
from pydantic import Field, StringConstraints, model_validator

from app.offensive import containers as c
from app.offensive.base import AttackContext, AttackOutput, AttackPreconditionError, Operation, Params
from app.offensive.exiftool import run_exiftool

CATEGORY = "metadata"

AsciiText = Annotated[
    str, StringConstraints(min_length=1, max_length=512, pattern=r"^[\x20-\x7E]+$"),
    Field(description="Printable ASCII, 1-512 characters."),
]

# EXIF tag numbers
TAG_IMAGE_DESCRIPTION = 0x010E
TAG_SOFTWARE = 0x0131
TAG_DATETIME = 0x0132
TAG_ARTIST = 0x013B
TAG_COPYRIGHT = 0x8298
TAG_EXIF_IFD = 0x8769
TAG_DATETIME_ORIGINAL = 0x9003

_IFD0_TAGS = {
    "description": TAG_IMAGE_DESCRIPTION,
    "artist": TAG_ARTIST,
    "copyright": TAG_COPYRIGHT,
    "software": TAG_SOFTWARE,
}
_PNG_KEYWORDS = {
    "description": b"Description",
    "artist": b"Author",
    "copyright": b"Copyright",
    "software": b"Software",
    "datetime_original": b"Creation Time",
}
_EXIFTOOL_TAGS = {
    "description": "EXIF:ImageDescription",
    "artist": "EXIF:Artist",
    "copyright": "EXIF:Copyright",
    "software": "EXIF:Software",
    "datetime": "EXIF:ModifyDate",
    "datetime_original": "EXIF:DateTimeOriginal",
}


_TIFF_REMOVABLE = [
    "EXIF:ImageDescription", "EXIF:Artist", "EXIF:Copyright", "EXIF:Software", "EXIF:ModifyDate",
    "EXIF:Make", "EXIF:Model", "EXIF:HostComputer", "ExifIFD:all", "GPS:all", "XMP:all", "IPTC:all",
    "Photoshop:all",
]


class SetFieldsParams(Params):
    description: AsciiText | None = None
    artist: AsciiText | None = None
    copyright: AsciiText | None = None
    software: AsciiText | None = None
    datetime: Annotated[DateTime | None, Field(description="ISO 8601; naive values are treated as UTC.")] = None
    datetime_original: DateTime | None = None

    @model_validator(mode="after")
    def _at_least_one(self) -> SetFieldsParams:
        if not any(v is not None for v in self.model_dump().values()):
            raise ValueError("set at least one metadata field")
        return self

    def exif_values(self) -> dict[str, str]:
        out: dict[str, str] = {}
        for name, value in self.model_dump().items():
            if value is None:
                continue
            out[name] = exif_datetime(value) if isinstance(value, DateTime) else value
        return out


class RemoveMetadataParams(Params):
    keep_icc_profile: bool = Field(
        default=True, description="Keep the ICC colour profile (removing it can change displayed colours)."
    )


def _as_utc(value: DateTime) -> DateTime:
    return value.replace(tzinfo=UTC) if value.tzinfo is None else value.astimezone(UTC)


def exif_datetime(value: DateTime) -> str:
    return _as_utc(value).strftime("%Y:%m:%d %H:%M:%S")


def _updated_exif(existing_tiff: bytes | None, values: dict[str, str]) -> bytes:
    """Return a TIFF-structured EXIF block (with 'Exif\\0\\0' header) with ``values`` applied."""
    exif = Image.Exif()
    if existing_tiff:
        exif.load(existing_tiff)
    for name, tag in _IFD0_TAGS.items():
        if name in values:
            exif[tag] = values[name]
    if "datetime" in values:
        exif[TAG_DATETIME] = values["datetime"]
    if "datetime_original" in values:
        exif.get_ifd(TAG_EXIF_IFD)[TAG_DATETIME_ORIGINAL] = values["datetime_original"]
    return exif.tobytes()


# --- set_fields -----------------------------------------------------------------------------------------------


def _set_jpeg(data: bytes, values: dict[str, str]) -> tuple[bytes, dict]:
    jpeg = c.parse_jpeg(data)
    existing = next((s for s in jpeg.segments if c.is_exif_segment(s)), None)
    new_payload = _updated_exif(existing.payload if existing else None, values)
    if not new_payload.startswith(c.EXIF_HEADER):
        new_payload = c.EXIF_HEADER + new_payload
    new_segment = c.JpegSegment(c.APP1, new_payload)
    if existing is not None:
        jpeg.segments = [new_segment if s is existing else s for s in jpeg.segments]
    else:
        jpeg.segments = c.insert_after_app0(jpeg.segments, new_segment)
    details = {
        "method": "lossless JPEG segment rewrite",
        "exif_block": "replaced" if existing else "inserted",
        "note": "The EXIF block is re-serialised; an embedded EXIF thumbnail (IFD1) is not preserved.",
    }
    return jpeg.to_bytes(), details


def _png_text_chunk(keyword: bytes, text: str) -> c.PngChunk:
    return c.PngChunk(b"tEXt", keyword + b"\x00" + text.encode("latin-1"))


def _png_time_chunk(value: DateTime) -> c.PngChunk:
    t = _as_utc(value)
    return c.PngChunk(b"tIME", struct.pack(">HBBBBB", t.year, t.month, t.day, t.hour, t.minute, t.second))


def _set_png(data: bytes, params: SetFieldsParams) -> tuple[bytes, dict]:
    values = params.exif_values()
    chunks = c.parse_png(data)
    replace_keywords = {_PNG_KEYWORDS[k] for k in values if k in _PNG_KEYWORDS}
    replace_time = params.datetime is not None
    kept = [
        ch
        for ch in chunks
        if ch.keyword not in replace_keywords and not (replace_time and ch.type == b"tIME")
    ]
    new_chunks = [_png_text_chunk(_PNG_KEYWORDS[k], v) for k, v in values.items() if k in _PNG_KEYWORDS]
    if params.datetime is not None:
        new_chunks.append(_png_time_chunk(params.datetime))
    updated_exif = False
    for i, ch in enumerate(kept):
        if ch.type == b"eXIf":  # keep an existing EXIF block consistent with the text chunks
            block = _updated_exif(c.EXIF_HEADER + ch.data, values)
            kept[i] = c.PngChunk(b"eXIf", block[len(c.EXIF_HEADER):] if block.startswith(c.EXIF_HEADER) else block)
            updated_exif = True
    out = c.build_png(c.insert_before_idat(kept, new_chunks))
    return out, {
        "method": "lossless PNG chunk rewrite",
        "text_chunks_written": sorted(k.decode() for k in replace_keywords),
        "time_chunk_written": replace_time,
        "exif_chunk_updated": updated_exif,
    }


def set_fields(ctx: AttackContext, p: SetFieldsParams) -> AttackOutput:
    fmt = ctx.source.format
    values = p.exif_values()
    if fmt.name == "JPEG":
        data, details = _set_jpeg(ctx.source.data, values)
    elif fmt.name == "PNG":
        data, details = _set_png(ctx.source.data, p)
    elif fmt.name in ("WEBP", "TIFF"):
        data, details = _with_exiftool(ctx, [f"-{_EXIFTOOL_TAGS[k]}={v}" for k, v in values.items()])
    else:
        raise AttackPreconditionError(f"{fmt.name} files have no standard EXIF metadata container.")
    details["fields_set"] = sorted(values)
    details["values_written"] = values
    return AttackOutput(data=data, format=fmt, details={"reencoded": False, **details})


# --- remove_metadata --------------------------------------------------------------------------------------------


def remove_metadata(ctx: AttackContext, p: RemoveMetadataParams) -> AttackOutput:
    fmt = ctx.source.format
    if fmt.name == "JPEG":
        jpeg = c.parse_jpeg(ctx.source.data)
        removed = [c.segment_label(s) for s in jpeg.segments if c.is_removable_metadata(s, p.keep_icc_profile)]
        jpeg.segments = [s for s in jpeg.segments if not c.is_removable_metadata(s, p.keep_icc_profile)]
        data = jpeg.to_bytes()
        details = {"method": "lossless JPEG segment removal", "removed": removed}
    elif fmt.name == "PNG":
        chunks = c.parse_png(ctx.source.data)
        drop = c.TEXT_CHUNKS | {b"eXIf", b"tIME"} | (set() if p.keep_icc_profile else {b"iCCP"})
        removed = [ch.type.decode() for ch in chunks if ch.type in drop]
        data = c.build_png([ch for ch in chunks if ch.type not in drop])
        details = {"method": "lossless PNG chunk removal", "removed": removed}
    elif fmt.name == "WEBP":
        args = ["-all="] + (["-tagsfromfile", "@", "-icc_profile"] if p.keep_icc_profile else [])
        data, details = _with_exiftool(ctx, args)
        removed = ["all writable metadata (ExifTool -all=)"]
    elif fmt.name == "TIFF":
        # In TIFF, IFD0 also holds the image structure, so ExifTool refuses "-all=". Remove the descriptive
        # IFD0 tags and the separate metadata directories explicitly instead.
        args = [f"-{tag}=" for tag in _TIFF_REMOVABLE] + ([] if p.keep_icc_profile else ["-ICC_Profile:all="])
        data, details = _with_exiftool(ctx, args)
        removed = ["descriptive IFD0 tags, EXIF, GPS, XMP, IPTC and Photoshop directories (ExifTool)"]
    else:
        raise AttackPreconditionError(f"{fmt.name} files have no standard metadata container to remove.")
    if not removed:
        details["note"] = "The file contained no removable metadata; output is identical to the original."
    return AttackOutput(data=data, format=fmt, details={"reencoded": False, **details})


def _with_exiftool(ctx: AttackContext, args: list[str]) -> tuple[bytes, dict]:
    if not ctx.exiftool_path:
        raise AttackPreconditionError(
            f"Metadata editing for {ctx.source.format.name} requires ExifTool, which is not installed. "
            "JPEG and PNG are supported without it."
        )
    data = run_exiftool(ctx.exiftool_path, ctx.source.data, ctx.source.format.extension, args, ctx.tmp_dir)
    details: dict = {"method": "ExifTool"}
    if data == ctx.source.data:
        details["note"] = "ExifTool made no change to this file; output is identical to the original."
    return data, details


OPERATIONS = [
    Operation(CATEGORY, "set_fields", "Change metadata fields",
              "Set description, author, copyright, software and timestamps without touching pixel data.",
              SetFieldsParams, set_fields, False),
    Operation(CATEGORY, "remove_metadata", "Remove metadata",
              "Strip EXIF, XMP, IPTC, comments and text chunks without touching pixel data.",
              RemoveMetadataParams, remove_metadata, False),
]
