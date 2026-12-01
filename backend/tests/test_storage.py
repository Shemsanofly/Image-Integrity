import io
import os
import stat

import pytest

from app.core.errors import StorageError, UploadTooLargeError
from app.core.hashing import sha256_bytes
from app.core.storage import StorageArea, StorageService


@pytest.fixture
def storage(tmp_path):
    service = StorageService(tmp_path / "storage")
    service.initialise()
    return service


def test_initialise_creates_all_areas(storage):
    for area in StorageArea:
        assert (storage.root / area.value).is_dir()


def test_stage_upload_hashes_and_limits(storage):
    data = b"x" * 5000
    staged = storage.stage_upload(io.BytesIO(data), max_bytes=10_000)
    assert staged.size == 5000
    assert staged.sha256 == sha256_bytes(data)
    assert staged.head == data[: StorageService.HEAD_BYTES]
    assert staged.path.read_bytes() == data
    assert staged.path.parent == storage.root / "tmp"


def test_stage_upload_rejects_oversize_and_cleans_up(storage):
    with pytest.raises(UploadTooLargeError):
        storage.stage_upload(io.BytesIO(b"x" * 10_001), max_bytes=10_000)
    assert list((storage.root / "tmp").iterdir()) == []


def test_store_copy_uses_random_names_and_is_read_only(storage, tmp_path):
    src = tmp_path / "src.bin"
    src.write_bytes(b"original")
    a = storage.store_copy(src, StorageArea.ORIGINALS, "png", read_only=True)
    b = storage.store_copy(src, StorageArea.ORIGINALS, "png", read_only=True)
    assert a.stored_filename != b.stored_filename
    assert a.relative_path == f"originals/{a.stored_filename}"
    assert a.absolute_path.read_bytes() == b"original"
    if os.name == "posix":
        mode = stat.S_IMODE(a.absolute_path.stat().st_mode)
        assert mode & (stat.S_IWUSR | stat.S_IWGRP | stat.S_IWOTH) == 0


def test_never_overwrites_existing_file(storage, tmp_path, monkeypatch):
    src = tmp_path / "src.bin"
    src.write_bytes(b"new content")
    first = storage.store_copy(src, StorageArea.ORIGINALS, "png")
    # Force a name collision: storage must refuse rather than overwrite.
    monkeypatch.setattr(StorageService, "new_stored_filename", staticmethod(lambda ext: first.stored_filename))
    src.write_bytes(b"attacker content")
    with pytest.raises(StorageError):
        storage.store_copy(src, StorageArea.ORIGINALS, "png")
    assert first.absolute_path.read_bytes() == b"new content"


def test_store_bytes_cannot_target_originals(storage):
    with pytest.raises(StorageError):
        storage.store_bytes(b"data", StorageArea.ORIGINALS, "png")
    stored = storage.store_bytes(b"data", StorageArea.VERSIONS, "png")
    assert storage.resolve(stored.relative_path) == stored.absolute_path


@pytest.mark.parametrize(
    "bad",
    [
        "../../etc/passwd",
        "/etc/passwd",
        "originals/../../secret.png",
        "originals/notrandom.png",
        "unknownarea/0123456789abcdef0123456789abcdef.png",
        "originals/0123456789abcdef0123456789abcdef.png/extra",
        "originals\\..\\..\\x",
        "",
    ],
)
def test_resolve_rejects_traversal_and_foreign_names(storage, bad):
    with pytest.raises(StorageError):
        storage.resolve(bad)


def test_resolve_rejects_symlink_escape(storage, tmp_path):
    outside = tmp_path / "outside.png"
    outside.write_bytes(b"secret")
    name = "0123456789abcdef0123456789abcdef.png"
    (storage.root / "originals" / name).symlink_to(outside)
    with pytest.raises(StorageError):
        storage.resolve(f"originals/{name}")


def test_delete_refuses_outside_root(storage, tmp_path):
    outside = tmp_path / "keep.txt"
    outside.write_text("keep")
    with pytest.raises(StorageError):
        storage.delete(outside)
    assert outside.exists()


def test_invalid_extension_rejected(storage):
    with pytest.raises(StorageError):
        storage.new_stored_filename("../png")
