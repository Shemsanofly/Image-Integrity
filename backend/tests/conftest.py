from __future__ import annotations

import io
from collections.abc import Callable, Iterator
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from PIL import Image as PILImage

from app.core.config import Settings
from app.main import create_app


def make_image_bytes(
    fmt: str = "PNG",
    size: tuple[int, int] = (64, 48),
    color: tuple[int, int, int] = (200, 30, 30),
    *,
    exif: dict[int, str] | None = None,
    pattern: bool = True,
) -> bytes:
    """Deterministic test image: same arguments always yield the same bytes."""
    img = PILImage.new("RGB", size, color)
    if pattern:
        for x in range(0, size[0], 4):
            for y in range(0, size[1], 4):
                img.putpixel((x, y), ((x * 7) % 256, (y * 11) % 256, (x + y) % 256))
    buf = io.BytesIO()
    save_kwargs: dict = {}
    if exif:
        exif_obj = PILImage.Exif()
        for tag, value in exif.items():
            exif_obj[tag] = value
        save_kwargs["exif"] = exif_obj
    if fmt == "JPEG":
        save_kwargs["quality"] = 90
    img.save(buf, format=fmt, **save_kwargs)
    return buf.getvalue()


@pytest.fixture
def image_factory() -> Callable[..., bytes]:
    return make_image_bytes


@pytest.fixture
def settings(tmp_path: Path) -> Settings:
    return Settings(
        _env_file=None,
        environment="test",
        storage_dir=tmp_path / "storage",
        database_path=tmp_path / "data" / "test.db",
        signing_key_path=tmp_path / "keys" / "signing.pem",
        max_upload_bytes=2 * 1024 * 1024,
        max_image_pixels=4_000_000,
        decode_timeout_seconds=20,
    )


@pytest.fixture
def client(settings: Settings) -> Iterator[TestClient]:
    app = create_app(settings)
    with TestClient(app) as test_client:
        yield test_client


@pytest.fixture
def services(client: TestClient):
    return client.app.state.services


def upload(client: TestClient, data: bytes, filename: str = "photo.png", content_type: str = "image/png", **kw):
    return client.post("/api/images/register", files={"file": (filename, data, content_type)}, **kw)
