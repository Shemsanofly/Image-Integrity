import base64
import hashlib
import json

from cryptography.hazmat.primitives import serialization
from sqlalchemy import select

from app.core.hashing import sha256_file
from app.defensive.signing import verify_signature
from app.models import AuditLog, Image, TrustedReference
from tests.conftest import make_image_bytes, upload


def test_register_png_end_to_end(client, services):
    data = make_image_bytes("PNG", size=(64, 48))
    resp = upload(client, data, filename="holiday.png")
    assert resp.status_code == 201, resp.text
    body = resp.json()
    image = body["image"]
    ref = body["trusted_reference"]

    expected_hash = hashlib.sha256(data).hexdigest()
    assert image["sha256"] == expected_hash
    assert image["file_size"] == len(data)
    assert image["image_format"] == "PNG"
    assert image["mime_type"] == "image/png"
    assert (image["width"], image["height"]) == (64, 48)
    assert image["original_filename"] == "holiday.png"
    assert body["extension_matches_content"] is True

    # Stored original is byte-identical, lives in originals/, and its name is not the client's name.
    with services.session_factory() as db:
        row = db.get(Image, image["id"])
        assert row.file_path.startswith("originals/")
        assert "holiday" not in row.stored_filename
        stored = services.storage.resolve(row.file_path)
        assert stored.read_bytes() == data
        assert sha256_file(stored) == expected_hash

        db_ref = db.scalar(select(TrustedReference).where(TrustedReference.image_id == image["id"]))
        assert db_ref.sha256 == expected_hash
        audit = db.scalars(select(AuditLog).where(AuditLog.entity_id == image["id"])).all()
        assert [a.event_type for a in audit] == ["IMAGE_REGISTERED"]

    # The trusted reference is signed and verifiable with the published public key only.
    record = json.loads(ref["canonical_record"])
    assert record["image_id"] == image["id"]
    assert record["sha256"] == expected_hash
    assert record["signing_key_id"] == ref["signing_key_id"]
    pub = client.get("/api/keys/public").json()
    assert pub["key_id"] == ref["signing_key_id"]
    public_key = serialization.load_pem_public_key(pub["public_key_pem"].encode())
    assert verify_signature(public_key, ref["canonical_record"].encode(), ref["digital_signature"])
    assert len(base64.b64decode(ref["digital_signature"])) == 64

    # No temp files left behind
    assert list((services.storage.root / "tmp").iterdir()) == []


def test_register_jpeg_with_exif(client):
    data = make_image_bytes("JPEG", exif={0x010E: "A description", 0x013B: "Author"})
    resp = upload(client, data, filename="camera.jpeg", content_type="image/jpeg")
    assert resp.status_code == 201, resp.text
    assert resp.json()["image"]["image_format"] == "JPEG"
    assert resp.json()["extension_matches_content"] is True


def test_extension_and_declared_type_are_not_trusted(client):
    png = make_image_bytes("PNG")
    resp = upload(client, png, filename="fake.jpg", content_type="image/jpeg")
    assert resp.status_code == 201
    body = resp.json()
    assert body["image"]["image_format"] == "PNG"
    assert body["image"]["mime_type"] == "image/png"
    assert body["declared_content_type"] == "image/jpeg"
    assert body["extension_matches_content"] is False


def test_duplicate_registration_returns_conflict(client):
    data = make_image_bytes("PNG", color=(1, 2, 3))
    first = upload(client, data).json()
    resp = upload(client, data, filename="again.png")
    assert resp.status_code == 409
    err = resp.json()["error"]
    assert err["code"] == "duplicate_image"
    assert err["details"]["existing_image_id"] == first["image"]["id"]
    assert client.get("/api/images").json()["total"] == 1


def test_svg_rejected_and_nothing_stored(client, services):
    svg = b'<svg xmlns="http://www.w3.org/2000/svg" onload="alert(1)"><rect width="10" height="10"/></svg>'
    resp = upload(client, svg, filename="evil.svg", content_type="image/svg+xml")
    assert resp.status_code == 415
    assert resp.json()["error"]["code"] == "unsupported_format"
    assert list((services.storage.root / "originals").iterdir()) == []
    assert list((services.storage.root / "tmp").iterdir()) == []
    with services.session_factory() as db:
        events = db.scalars(select(AuditLog)).all()
        assert [e.event_type for e in events] == ["IMAGE_REGISTRATION_REJECTED"]


def test_corrupt_image_rejected(client, services):
    data = make_image_bytes("PNG", size=(100, 100))
    resp = upload(client, data[:200], filename="broken.png")
    assert resp.status_code == 422
    assert resp.json()["error"]["code"] == "invalid_image"
    assert list((services.storage.root / "originals").iterdir()) == []


def test_oversized_upload_rejected(client, services):
    data = b"\x89PNG\r\n\x1a\n" + b"\x00" * (services.settings.max_upload_bytes + 10)
    resp = upload(client, data)
    assert resp.status_code == 413
    assert resp.json()["error"]["code"] == "upload_too_large"
    assert list((services.storage.root / "tmp").iterdir()) == []


def test_client_filename_is_sanitised(client):
    data = make_image_bytes("PNG", color=(9, 9, 9))
    resp = upload(client, data, filename="../../etc/‮passwd.png")
    assert resp.status_code == 201
    assert resp.json()["image"]["original_filename"] == "passwd.png"


def test_missing_file_field_is_validation_error(client):
    resp = client.post("/api/images/register", data={"nothing": "here"})
    assert resp.status_code == 422
    assert resp.json()["error"]["code"] == "validation_error"


def test_list_get_versions_and_content(client):
    ids = []
    for i in range(3):
        resp = upload(client, make_image_bytes("PNG", color=(i, 100, 100)), filename=f"img{i}.png")
        ids.append(resp.json()["image"]["id"])

    listing = client.get("/api/images", params={"limit": 2}).json()
    assert listing["total"] == 3
    assert len(listing["items"]) == 2

    detail = client.get(f"/api/images/{ids[0]}").json()
    assert detail["id"] == ids[0]
    assert detail["trusted_reference"]["sha256"] == detail["sha256"]
    assert detail["version_count"] == 0

    assert client.get(f"/api/images/{ids[0]}/versions").json() == []

    content = client.get(f"/api/images/{ids[0]}/content")
    assert content.status_code == 200
    assert content.headers["content-type"] == "image/png"
    assert content.headers["x-content-type-options"] == "nosniff"
    assert hashlib.sha256(content.content).hexdigest() == detail["sha256"]


def test_unknown_and_malformed_ids(client):
    missing = "00000000-0000-4000-8000-000000000000"
    assert client.get(f"/api/images/{missing}").status_code == 404
    assert client.get(f"/api/images/{missing}/versions").status_code == 404
    assert client.get(f"/api/images/{missing}/content").status_code == 404
    assert client.get("/api/images/not-a-uuid").status_code == 422
    assert client.get("/api/images/..%2F..%2Fetc%2Fpasswd/content").status_code in (404, 422)


def test_responses_never_expose_internal_paths(client, services):
    data = make_image_bytes("PNG", color=(5, 6, 7))
    resp = upload(client, data)
    image_id = resp.json()["image"]["id"]
    root = str(services.storage.root)
    for r in (
        resp,
        client.get("/api/images"),
        client.get(f"/api/images/{image_id}"),
        upload(client, data),  # 409
        upload(client, b"garbage"),  # 415
        client.get("/api/keys/public"),
        client.get("/api/health"),
    ):
        text = r.text
        assert root not in text
        assert "stored_filename" not in text
        assert "file_path" not in text
        assert "PRIVATE KEY" not in text


def test_original_file_is_unchanged_after_registration_and_reads(client, services):
    data = make_image_bytes("PNG", color=(77, 77, 77))
    image_id = upload(client, data).json()["image"]["id"]
    for _ in range(3):
        client.get(f"/api/images/{image_id}/content")
    with services.session_factory() as db:
        path = services.storage.resolve(db.get(Image, image_id).file_path)
    assert path.read_bytes() == data
