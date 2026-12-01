"""API tests for the defensive module (specification §13, "Defensive tests")."""

from __future__ import annotations

import hashlib
import io

import pytest
from PIL import Image as PILImage
from sqlalchemy import select, text

from app.models import AuditLog, VerificationRecord
from tests.conftest import make_image_bytes, upload


def register(client, fmt="PNG", color=(10, 20, 30), **kw) -> dict:
    data = make_image_bytes(fmt, color=color, **kw)
    resp = upload(client, data, filename=f"orig.{fmt.lower()}")
    assert resp.status_code == 201, resp.text
    return {**resp.json()["image"], "bytes": data}


def verify(client, data: bytes, filename="submitted.png", reference_image_id=None, **kw):
    form = {"reference_image_id": reference_image_id} if reference_image_id else None
    return client.post("/api/integrity/verify", files={"file": (filename, data, "application/octet-stream")},
                       data=form, **kw)


def attack_output(client, category, image_id, operation, parameters) -> bytes:
    exp = client.post(f"/api/attacks/{category}",
                      json={"image_id": image_id, "operation": operation, "parameters": parameters}).json()
    return client.get(exp["output"]["download_url"]).content


def test_unchanged_copy_is_authentic(client, services):
    img = register(client)
    resp = verify(client, img["bytes"])
    assert resp.status_code == 201
    body = resp.json()
    assert body["classification"] == "AUTHENTIC"
    assert body["signature_status"] == "VALID"
    assert body["reference_image_id"] == img["id"]
    d = body["details"]
    assert d["reference"]["resolution"] == "registered_sha256_match"
    assert d["hash_comparison"] == {
        "submitted_sha256": img["sha256"], "signed_reference_sha256": img["sha256"], "match": True,
        "compared_against": "SHA-256 inside the signed reference record",
    }
    assert d["comparison"]["pixels"]["differing_pixels"] == 0
    assert d["comparison"]["metadata_differences"]["identical"] is True
    assert any("not mean safe" in n for n in d["notes"])
    assert d["timing"]["hash_ms"] >= 0 and body["processing_time_ms"] > 0
    assert body["links"]["difference_image"] is None
    with services.session_factory() as db:
        rec = db.get(VerificationRecord, body["id"])
        assert rec.submitted_file_path.startswith("submissions/")
        events = db.scalars(select(AuditLog).where(AuditLog.entity_id == body["id"])).all()
        assert [e.event_type for e in events] == ["VERIFICATION_PERFORMED"]


def test_pixel_modification_detected_with_evidence(client):
    img = register(client)
    modified = attack_output(client, "pixel", img["id"], "draw_rectangle",
                             {"x": 4, "y": 4, "width": 10, "height": 10, "color": [0, 255, 0]})
    body = verify(client, modified).json()
    assert body["classification"] == "MODIFIED" and body["signature_status"] == "VALID"
    d = body["details"]
    assert d["reference"]["resolution"] == "lab_version" and d["reference"]["experiment_ids"]
    assert d["hash_comparison"]["match"] is False
    pixels = d["comparison"]["pixels"]
    assert pixels["differing_pixels"] == 100  # PNG is lossless: exactly the 10x10 rectangle
    assert pixels["changed_region"] == [4, 4, 14, 14]
    assert body["links"]["difference_image"]
    diff = client.get(body["links"]["difference_image"])
    assert diff.status_code == 200 and diff.headers["content-type"] == "image/png"
    assert PILImage.open(io.BytesIO(diff.content)).size == (64, 48)


def test_metadata_change_detected_although_pixels_identical(client):
    img = register(client, "JPEG", exif={0x013B: "Alice"})
    modified = attack_output(client, "metadata", img["id"], "set_fields", {"artist": "Mallory"})
    body = verify(client, modified, "m.jpg").json()
    assert body["classification"] == "MODIFIED"
    comp = body["details"]["comparison"]
    assert comp["pixels"]["differing_pixels"] == 0  # visually identical ...
    assert comp["metadata_differences"]["changed"]["EXIF:Artist"] == {"reference": "Alice", "submitted": "Mallory"}
    assert comp["difference_image_available"] is False  # ... yet MODIFIED: evidence never overrides the hash


def test_metadata_removal_detected(client):
    img = register(client, "JPEG", exif={0x013B: "Alice", 0x010E: "desc"})
    stripped = attack_output(client, "metadata", img["id"], "remove_metadata", {})
    body = verify(client, stripped, "s.jpg").json()
    assert body["classification"] == "MODIFIED"
    assert set(body["details"]["comparison"]["metadata_differences"]["removed"]) >= {"EXIF:Artist"}


def test_recompression_looks_similar_but_is_modified(client):
    img = register(client, "JPEG")
    recompressed = attack_output(client, "compression", img["id"], "jpeg_recompress", {"quality": 85})
    body = verify(client, recompressed, "r.jpg").json()
    assert body["classification"] == "MODIFIED"
    comp = body["details"]["comparison"]
    assert comp["perceptual_distance"] <= comp["perceptual_similarity_threshold"]
    assert comp["pixels"]["significant_percent"] < comp["pixels"]["differing_percent"]


def test_format_conversion_detected(client):
    img = register(client, "PNG")
    converted = attack_output(client, "compression", img["id"], "convert_format", {"target_format": "JPEG"})
    body = verify(client, converted, "c.jpg").json()
    assert body["classification"] == "MODIFIED"
    assert body["details"]["comparison"]["same_format"] is False


def test_geometric_change_reports_dimension_mismatch(client):
    img = register(client)
    rotated = attack_output(client, "transform", img["id"], "rotate", {"angle": 90})
    body = verify(client, rotated).json()
    assert body["classification"] == "MODIFIED"
    comp = body["details"]["comparison"]
    assert comp["same_dimensions"] is False and comp["pixels"]["available"] is False
    assert body["links"]["difference_image"] is None


def test_replacement_detected_when_reference_supplied(client):
    original = register(client, "PNG", color=(1, 1, 1))
    other = register(client, "JPEG", color=(250, 10, 10))
    body = verify(client, other["bytes"], "looks-fine.jpg", reference_image_id=original["id"]).json()
    assert body["classification"] == "MODIFIED"
    assert body["reference_image_id"] == original["id"]
    assert body["details"]["reference"]["resolution"] == "explicit"
    assert body["details"]["matches_other_registered_image"]["image_id"] == other["id"]
    # Without saying which image it should be, the substitute is simply authentic *as itself*
    alone = verify(client, other["bytes"], "x.jpg").json()
    assert alone["classification"] == "AUTHENTIC" and alone["reference_image_id"] == other["id"]


def test_unregistered_image_is_unknown_not_modified(client):
    register(client)
    body = verify(client, make_image_bytes("PNG", color=(200, 200, 0), pattern=False)).json()
    assert body["classification"] == "UNKNOWN"
    assert body["signature_status"] == "NOT_CHECKED"
    assert body["reference_image_id"] is None
    assert body["details"]["hash_comparison"] is None


def test_unknown_lists_visually_similar_images_as_hint_only(client):
    img = register(client, "PNG", size=(120, 90), color=(180, 30, 30))
    resized = PILImage.open(io.BytesIO(img["bytes"])).resize((60, 45))
    buf = io.BytesIO()
    resized.save(buf, "PNG")  # modified outside the lab: no recorded version links it
    body = verify(client, buf.getvalue()).json()
    assert body["classification"] == "UNKNOWN"
    similar = body["details"]["similar_registered_images"]
    assert similar and similar[0]["image_id"] == img["id"]
    # With the expected reference supplied explicitly, the same file is MODIFIED
    explicit = verify(client, buf.getvalue(), reference_image_id=img["id"]).json()
    assert explicit["classification"] == "MODIFIED"


@pytest.mark.parametrize(
    ("data", "code"),
    [
        (b'<svg xmlns="http://www.w3.org/2000/svg"/>', "unsupported_format"),
        (b"", "unsupported_format"),
        (b"\x89PNG\r\n\x1a\n" + b"\x00" * 40, "invalid_image"),
    ],
)
def test_invalid_files_are_recorded(client, data, code):
    body = verify(client, data, "bad.png").json()
    assert body["classification"] == "INVALID_FILE"
    assert body["details"]["submitted"]["valid"] is False
    assert body["details"]["submitted"]["validation_error"]["code"] == code
    sub = client.get(body["links"]["submission"])
    assert sub.headers["content-type"] == "application/octet-stream"
    assert sub.headers["content-disposition"].startswith("attachment")
    assert sub.content == data


def test_corrupted_lab_output_is_invalid_file_with_reference_evidence(client):
    img = register(client)
    truncated = attack_output(client, "binary", img["id"], "truncate", {"keep_fraction": 0.5})
    body = verify(client, truncated).json()
    assert body["classification"] == "INVALID_FILE"
    assert body["reference_image_id"] == img["id"]  # evidence: it came from this image's experiment
    assert body["details"]["hash_comparison"]["match"] is False
    assert body["details"]["comparison"]["available"] is False


def test_tampered_reference_gives_reference_untrusted(client, services):
    img = register(client)
    with services.session_factory() as db:
        db.execute(text("UPDATE trusted_references SET canonical_record = replace(canonical_record, :a, :b) "
                        "WHERE image_id = :i"), {"a": img["sha256"], "b": "0" * 64, "i": img["id"]})
        db.commit()
    body = verify(client, img["bytes"]).json()
    assert body["classification"] == "REFERENCE_UNTRUSTED"
    assert body["signature_status"] == "INVALID"
    assert body["details"]["signature"]["reasons"]
    ref = client.post(f"/api/integrity/verify-reference/{img['id']}").json()
    assert ref["trusted"] is False and ref["signature_status"] == "INVALID"


def test_attacker_rehashes_db_column_to_match_forgery(client, services):
    """Attacker without the key points the DB at a forged file's hash: lookup succeeds, trust does not."""
    img = register(client)
    forged = make_image_bytes("PNG", color=(99, 0, 0))
    forged_hash = hashlib.sha256(forged).hexdigest()
    with services.session_factory() as db:
        db.execute(text("UPDATE images SET sha256=:h WHERE id=:i"), {"h": forged_hash, "i": img["id"]})
        db.execute(text("UPDATE trusted_references SET sha256=:h WHERE image_id=:i"), {"h": forged_hash, "i": img["id"]})
        db.commit()
    body = verify(client, forged).json()
    assert body["classification"] == "REFERENCE_UNTRUSTED"
    assert any("does not match the signed record" in r for r in body["details"]["signature"]["reasons"])


def test_verify_reference_endpoint(client, services):
    img = register(client)
    ref = client.post(f"/api/integrity/verify-reference/{img['id']}").json()
    assert ref["trusted"] is True and ref["signature_status"] == "VALID" and ref["reasons"] == []
    assert ref["signing_key_id"] == ref["trusted_key_id"] == services.signer.key_id
    assert ref["signed_record"]["sha256"] == img["sha256"]
    assert ref["stored_original_intact"] is True
    assert client.post("/api/integrity/verify-reference/00000000-0000-4000-8000-000000000000").status_code == 404


def test_unknown_explicit_reference_is_404_and_nothing_recorded(client, services):
    resp = verify(client, make_image_bytes("PNG"), reference_image_id="00000000-0000-4000-8000-000000000000")
    assert resp.status_code == 404
    with services.session_factory() as db:
        assert db.scalars(select(VerificationRecord)).all() == []
    assert list((services.storage.root / "submissions").iterdir()) == []


def test_records_listing_and_filters(client):
    img = register(client)
    verify(client, img["bytes"])
    verify(client, img["bytes"])
    verify(client, make_image_bytes("PNG", color=(3, 3, 3)))
    assert client.get("/api/integrity/records").json()["total"] == 3
    auth = client.get("/api/integrity/records", params={"classification": "AUTHENTIC"}).json()
    assert auth["total"] == 2
    assert client.get("/api/integrity/records", params={"reference_image_id": img["id"]}).json()["total"] == 2
    one = auth["items"][0]
    assert client.get(f"/api/integrity/records/{one['id']}").json()["id"] == one["id"]
    assert client.get("/api/integrity/records/00000000-0000-4000-8000-000000000000").status_code == 404
    assert client.get("/api/integrity/records", params={"classification": "SAFE"}).status_code == 422


def test_submission_served_and_identical(client):
    img = register(client)
    body = verify(client, img["bytes"]).json()
    sub = client.get(body["links"]["submission"])
    assert sub.status_code == 200 and sub.headers["content-type"] == "image/png"
    assert hashlib.sha256(sub.content).hexdigest() == img["sha256"]


def test_verification_never_alters_registered_original(client, services):
    img = register(client)
    from app.models import Image

    with services.session_factory() as db:
        path = services.storage.resolve(db.get(Image, img["id"]).file_path)
    for data in (img["bytes"], b"junk", make_image_bytes("PNG", color=(5, 5, 5))):
        verify(client, data)
        verify(client, data, reference_image_id=img["id"])
    assert path.read_bytes() == img["bytes"]


def test_verification_requires_token_when_configured(tmp_path):
    from fastapi.testclient import TestClient

    from app.core.config import Settings
    from app.main import create_app

    settings = Settings(_env_file=None, storage_dir=tmp_path / "s", database_path=tmp_path / "d.db",
                        signing_key_path=tmp_path / "k.pem", api_token="tok")
    with TestClient(create_app(settings)) as c:
        data = make_image_bytes("PNG")
        assert verify(c, data).status_code == 401
        assert verify(c, data, headers={"Authorization": "Bearer tok"}).status_code == 201


def test_responses_do_not_leak_paths(client, services):
    img = register(client)
    body = verify(client, img["bytes"])
    for r in (body, client.get("/api/integrity/records")):
        assert str(services.storage.root) not in r.text
        assert "submissions/" not in r.text
