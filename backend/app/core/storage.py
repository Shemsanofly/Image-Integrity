"""File storage for originals, attack versions, submissions and reports.

Security properties:

* Internal file names are random (``secrets.token_hex``) and never derived from client input.
* Paths stored in the database are relative to the storage root; every resolution is checked to stay
  inside the root (path traversal protection, defence in depth).
* Files are created with exclusive-create semantics, so an existing file can never be overwritten.
* Registered originals are made read-only once written.
"""

from __future__ import annotations

import hashlib
import os
import re
import secrets
import stat
from dataclasses import dataclass
from enum import StrEnum
from pathlib import Path, PurePosixPath
from typing import BinaryIO

from app.core.errors import StorageError, UploadTooLargeError

_STORED_NAME_RE = re.compile(r"^[0-9a-f]{32}\.[a-z0-9]{2,5}$")
_COPY_CHUNK = 1024 * 1024


class StorageArea(StrEnum):
    ORIGINALS = "originals"
    VERSIONS = "versions"
    SUBMISSIONS = "submissions"
    REPORTS = "reports"
    TMP = "tmp"


@dataclass(frozen=True)
class StagedUpload:
    """An upload written to the temporary area, with its digest computed while streaming."""

    path: Path
    size: int
    sha256: str
    head: bytes  # first bytes of the file, used for magic-byte format detection


@dataclass(frozen=True)
class StoredFile:
    area: StorageArea
    stored_filename: str
    relative_path: str  # POSIX-style, relative to the storage root, e.g. "originals/ab12...png"
    absolute_path: Path


class StorageService:
    HEAD_BYTES = 64

    def __init__(self, root: Path) -> None:
        self.root = root.resolve()

    # -- setup ------------------------------------------------------------------------------------------
    def initialise(self) -> None:
        for area in StorageArea:
            (self.root / area.value).mkdir(parents=True, exist_ok=True)

    # -- naming / path rules ----------------------------------------------------------------------------
    @staticmethod
    def new_stored_filename(extension: str) -> str:
        ext = extension.lower().lstrip(".")
        if not re.fullmatch(r"[a-z0-9]{2,5}", ext):
            raise StorageError("Invalid internal file extension.")
        return f"{secrets.token_hex(16)}.{ext}"

    def resolve(self, relative_path: str) -> Path:
        """Resolve a stored relative path, refusing anything that escapes the storage root."""
        pure = PurePosixPath(relative_path)
        if pure.is_absolute() or len(pure.parts) != 2 or ".." in pure.parts:
            raise StorageError("Invalid stored file reference.")
        area, name = pure.parts
        if area not in {a.value for a in StorageArea} or not _STORED_NAME_RE.fullmatch(name):
            raise StorageError("Invalid stored file reference.")
        candidate = (self.root / area / name).resolve()
        if not candidate.is_relative_to(self.root):
            raise StorageError("Invalid stored file reference.")
        return candidate

    # -- writing ----------------------------------------------------------------------------------------
    def stage_upload(self, stream: BinaryIO, max_bytes: int) -> StagedUpload:
        """Stream an untrusted upload into the tmp area, enforcing ``max_bytes`` and hashing on the fly."""
        tmp_path = self.root / StorageArea.TMP.value / f"{secrets.token_hex(16)}.upload"
        digest = hashlib.sha256()
        size = 0
        head = b""
        try:
            with tmp_path.open("xb") as out:
                while chunk := stream.read(_COPY_CHUNK):
                    size += len(chunk)
                    if size > max_bytes:
                        raise UploadTooLargeError(
                            f"File exceeds the maximum upload size of {max_bytes} bytes.",
                            details={"max_upload_bytes": max_bytes},
                        )
                    if len(head) < self.HEAD_BYTES:
                        head += chunk[: self.HEAD_BYTES - len(head)]
                    digest.update(chunk)
                    out.write(chunk)
        except BaseException:
            tmp_path.unlink(missing_ok=True)
            raise
        return StagedUpload(path=tmp_path, size=size, sha256=digest.hexdigest(), head=head)

    def store_copy(
        self, source: Path, area: StorageArea, extension: str, *, read_only: bool = False
    ) -> StoredFile:
        """Copy ``source`` into ``area`` under a fresh random name. Never overwrites an existing file."""
        if area is StorageArea.TMP:
            raise StorageError("Refusing to store a permanent file in the temporary area.")
        name = self.new_stored_filename(extension)
        dest = self.root / area.value / name
        try:
            with source.open("rb") as src, dest.open("xb") as dst:
                while chunk := src.read(_COPY_CHUNK):
                    dst.write(chunk)
                dst.flush()
                os.fsync(dst.fileno())
        except FileExistsError as exc:  # astronomically unlikely with 128-bit names, but never overwrite
            raise StorageError("Internal storage name collision; please retry.") from exc
        except OSError as exc:
            dest.unlink(missing_ok=True)
            raise StorageError("Could not write file to storage.") from exc
        if read_only:
            os.chmod(dest, stat.S_IRUSR | stat.S_IRGRP | stat.S_IROTH)
        return StoredFile(
            area=area,
            stored_filename=name,
            relative_path=f"{area.value}/{name}",
            absolute_path=dest,
        )

    def store_bytes(self, data: bytes, area: StorageArea, extension: str) -> StoredFile:
        """Write new bytes (e.g. an attack output) into ``area`` under a fresh random name."""
        if area in (StorageArea.TMP, StorageArea.ORIGINALS):
            raise StorageError("store_bytes may not write to this storage area.")
        name = self.new_stored_filename(extension)
        dest = self.root / area.value / name
        try:
            with dest.open("xb") as dst:
                dst.write(data)
        except OSError as exc:
            raise StorageError("Could not write file to storage.") from exc
        return StoredFile(area=area, stored_filename=name, relative_path=f"{area.value}/{name}", absolute_path=dest)

    def delete(self, stored: StoredFile | Path) -> None:
        """Remove a file (used only to roll back a failed transaction)."""
        path = stored.absolute_path if isinstance(stored, StoredFile) else stored
        if not path.resolve().is_relative_to(self.root):
            raise StorageError("Refusing to delete a file outside storage.")
        try:
            os.chmod(path, stat.S_IRUSR | stat.S_IWUSR)  # read-only files need this on Windows
        except FileNotFoundError:
            return
        path.unlink(missing_ok=True)
