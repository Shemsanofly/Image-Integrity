"""Handling of client-supplied file names.

Client file names are stored only as descriptive metadata. They are never used to build filesystem
paths. This module normalises them so they are safe to store and display.
"""

from __future__ import annotations

import unicodedata

MAX_FILENAME_LENGTH = 255
DEFAULT_FILENAME = "upload"


def sanitize_client_filename(name: str | None) -> str:
    if not name:
        return DEFAULT_FILENAME
    # Keep only the last path component, whichever separator the client used.
    name = name.replace("\\", "/").rsplit("/", 1)[-1]
    name = unicodedata.normalize("NFC", name)
    # Drop control and format characters (incl. bidi overrides that can disguise extensions).
    name = "".join(ch for ch in name if unicodedata.category(ch)[0] != "C")
    name = name.strip().strip(".")
    if not name:
        return DEFAULT_FILENAME
    return name[:MAX_FILENAME_LENGTH]


def extension_of(name: str) -> str:
    return name.rsplit(".", 1)[-1].lower() if "." in name else ""


_EQUIVALENT_EXTENSIONS = {
    "jpg": {"jpg", "jpeg", "jpe", "jfif"},
    "png": {"png"},
    "gif": {"gif"},
    "webp": {"webp"},
    "bmp": {"bmp", "dib"},
    "tiff": {"tif", "tiff"},
}


def extension_matches(name: str, canonical_extension: str) -> bool:
    return extension_of(name) in _EQUIVALENT_EXTENSIONS.get(canonical_extension, {canonical_extension})
