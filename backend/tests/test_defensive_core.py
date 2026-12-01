"""Unit tests for classification, trusted-reference verification and supplementary comparison."""

from __future__ import annotations

import io
import itertools
import json
import os
import sqlite3

import pytest
from fastapi.testclient import TestClient
from PIL import Image as PILImage
from sqlalchemy import text

from app.core.config import Settings
from app.defensive import comparison
from app.defensive.classification import EXPLANATIONS, classify
from app.defensive.reference import canonical_json, sign_reference
from app.defensive.reference_verification import verify_reference
from app.defensive.signing import ReferenceSigner
from app.main import create_app
from app.models import Classification, Image, SignatureStatus, TrustedReference
from tests.conftest import make_image_bytes, upload

H1, H2 = "a" * 64, "b" * 64


# --- classification -------------------------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("valid", "found", "trusted", "submitted", "signed", "expected"),
    [
        (True, True, True, H1, H1, Classification.AUTHENTIC),
        (True, True, True, H1, H1.upper(), Classification.AUTHENTIC),
        (True, True, True, H1, H2, Classification.MODIFIED),
        (True, False, False, H1, None, Classification.UNKNOWN),
        (True, True, False, H1, None, Classification.REFERENCE_UNTRUSTED),
        (True, True, False, H1, H1, Classification.REFERENCE_UNTRUSTED),  # matching hash but untrusted ref
        (False, True, True, H1, H1, Classification.INVALID_FILE),
        (False, False, False, H1, None, Classification.INVALID_FILE),
    ],
)
def test_classification_table(valid, found, trusted, submitted, signed, expected):
    result = classify(file_valid=valid, reference_found=found, reference_trusted=trusted,
                      submitted_sha256=submitted, signed_sha256=signed)
    assert result is expected


def test_unregistered_is_never_modified():
    for trusted, signed in itertools.product((True, False), (None, H2)):
        assert classify(file_valid=True, reference_found=False, reference_trusted=trusted,
                        submitted_sha256=H1, signed_sha256=signed) is Classification.UNKNOWN


def test_every_classification_has_explanation():
    assert set(EXPLANATIONS) == set(Classification)
    assert "safe" in EXPLANATIONS[Classification.AUTHENTIC]


# --- reference verification -----------------------------------------------------------------------------------


@pytest.fixture
def registered(client, services):
    data = make_image_bytes("PNG", color=(12, 34, 56))
    image_id = upload(client, data).json()["image"]["id"]
    return image_id


def check(services, image_id, *, with_storage=True):
    with services.session_factory() as db:
        image = db.get(Image, image_id)
        return verify_reference(image, public_key=services.signer.public_key, trusted_key_id=services.signer.key_id,
                                storage=services.storage if with_storage else None)


def tamper(services, statement, **params):
    with services.session_factory() as db:
        db.execute(text(statement), params)
        db.commit()


def test_fresh_reference_is_valid(services, registered):
    result = check(services, registered)
    assert result.status is SignatureStatus.VALID and result.reasons == []
    assert result.signed_sha256 is not None
    assert result.stored_original_intact is True


def test_edited_record_breaks_signature(services, registered):
    with services.session_factory() as db:
        ref = db.query(TrustedReference).filter_by(image_id=registered).one()
        record = ref.canonical_record.replace(ref.sha256, H2)
    tamper(services, "UPDATE trusted_references SET canonical_record=:r WHERE image_id=:i", r=record, i=registered)
    result = check(services, registered)
    assert result.status is SignatureStatus.INVALID
    assert any("signature" in r for r in result.reasons)
    assert result.signed_sha256 is None


@pytest.mark.parametrize(
    ("statement", "fragment"),
    [
        ("UPDATE images SET sha256=:h WHERE id=:i", "images.sha256"),
        ("UPDATE trusted_references SET sha256=:h WHERE image_id=:i", "trusted_references.sha256"),
        ("UPDATE images SET width=999 WHERE id=:i AND :h IS NOT NULL", "images.width"),
        ("UPDATE images SET image_format='JPEG' WHERE id=:i AND :h IS NOT NULL", "images.image_format"),
    ],
)
def test_database_columns_must_agree_with_signed_record(services, registered, statement, fragment):
    tamper(services, statement, h=H2, i=registered)
    result = check(services, registered, with_storage=False)
    assert result.status is SignatureStatus.INVALID
    assert any(fragment in r for r in result.reasons), result.reasons


def test_replaced_signature_rejected(services, registered):
    other = ReferenceSigner.load_or_create(services.storage.root.parent / "other.pem", passphrase=None,
                                           auto_generate=True)
    with services.session_factory() as db:
        record = db.query(TrustedReference).filter_by(image_id=registered).one().canonical_record
    forged = other.sign(record.encode()).signature_b64
    tamper(services, "UPDATE trusted_references SET digital_signature=:s WHERE image_id=:i", s=forged, i=registered)
    assert check(services, registered).status is SignatureStatus.INVALID


def test_record_resigned_by_attacker_key_rejected(services, registered):
    """An attacker with their own key rewrites record, signature and key id consistently."""
    attacker = ReferenceSigner.load_or_create(services.storage.root.parent / "attacker.pem", passphrase=None,
                                              auto_generate=True)
    with services.session_factory() as db:
        ref = db.query(TrustedReference).filter_by(image_id=registered).one()
        payload = json.loads(ref.canonical_record)
        payload["signing_key_id"] = attacker.key_id
        signed = sign_reference(attacker, payload)
    tamper(services, "UPDATE trusted_references SET canonical_record=:r, digital_signature=:s, signing_key_id=:k "
                     "WHERE image_id=:i", r=signed.canonical_record, s=signed.signature.signature_b64,
           k=attacker.key_id, i=registered)
    result = check(services, registered)
    assert result.status is SignatureStatus.INVALID
    assert any("not by the currently trusted key" in r for r in result.reasons)


def test_non_canonical_record_rejected(services, registered):
    with services.session_factory() as db:
        ref = db.query(TrustedReference).filter_by(image_id=registered).one()
        spaced = ref.canonical_record.replace(",", ", ", 1)
    tamper(services, "UPDATE trusted_references SET canonical_record=:r WHERE image_id=:i", r=spaced, i=registered)
    result = check(services, registered)
    assert any("canonical" in r for r in result.reasons)


def test_missing_reference_row(services, registered):
    tamper(services, "DELETE FROM trusted_references WHERE image_id=:i", i=registered)
    result = check(services, registered)
    assert result.status is SignatureStatus.INVALID
    assert "No trusted reference" in result.reasons[0]


def test_corrupted_stored_original_reported_separately(services, registered):
    with services.session_factory() as db:
        path = services.storage.resolve(db.get(Image, registered).file_path)
    os.chmod(path, 0o644)
    path.write_bytes(b"garbage")
    result = check(services, registered)
    assert result.status is SignatureStatus.VALID  # the signed record itself is intact
    assert result.stored_original_intact is False


def test_canonical_helper_round_trip():
    assert canonical_json({"b": 2, "a": 1}) == '{"a":1,"b":2}'


# --- comparison -----------------------------------------------------------------------------------------------


def _png(img: PILImage.Image) -> bytes:
    buf = io.BytesIO()
    img.save(buf, "PNG")
    return buf.getvalue()


def test_pixel_statistics_exact_counts():
    base = PILImage.new("RGB", (20, 10), (100, 100, 100))
    changed = base.copy()
    for x in range(5):
        changed.putpixel((x, 0), (104, 100, 100))  # small change (4 levels)
    changed.putpixel((10, 5), (200, 100, 100))  # large change
    stats = comparison.pixel_statistics(_png(base), _png(changed), 10_000)
    assert stats["available"] and stats["total_pixels"] == 200
    assert stats["differing_pixels"] == 6
    assert stats["significant_pixels"] == 1
    assert stats["max_channel_difference"] == 100
    assert stats["changed_region"] == [0, 0, 11, 6]
    assert stats["differing_percent"] == 3.0


def test_pixel_statistics_identical_and_size_mismatch():
    img = _png(PILImage.new("RGB", (8, 8), (1, 2, 3)))
    same = comparison.pixel_statistics(img, img, 10_000)
    assert same["differing_pixels"] == 0 and same["changed_region"] is None
    other = comparison.pixel_statistics(img, _png(PILImage.new("RGB", (9, 8))), 10_000)
    assert other["available"] is False and "Dimensions differ" in other["reason"]


def test_difference_image_marks_changed_pixels_red():
    base = PILImage.new("RGB", (10, 10), (50, 50, 50))
    changed = base.copy()
    changed.putpixel((3, 3), (250, 50, 50))
    png = comparison.difference_image(_png(base), _png(changed), 10_000)
    out = PILImage.open(io.BytesIO(png)).convert("RGB")
    r, g, b = out.getpixel((3, 3))
    assert r > 200 and g == 0 and b == 0
    r0, g0, b0 = out.getpixel((0, 0))
    assert r0 == g0 == b0  # unchanged pixels are grey
    assert comparison.difference_image(_png(base), _png(PILImage.new("RGB", (5, 5))), 10_000) is None


def test_metadata_differences():
    ref = {"exif": {"Artist": "Alice", "Software": "Cam"}, "text": {}, "icc_profile_bytes": 100}
    sub = {"exif": {"Artist": "Mallory", "ImageDescription": "x"}, "text": {}, "icc_profile_bytes": None}
    diff = comparison.metadata_differences(ref, sub)
    assert diff["changed"] == {"EXIF:Artist": {"reference": "Alice", "submitted": "Mallory"}}
    assert diff["added"] == {"EXIF:ImageDescription": "x"}
    assert set(diff["removed"]) == {"EXIF:Software", "ICC profile"}
    assert diff["identical"] is False
    assert comparison.metadata_differences(ref, ref)["identical"] is True


def test_hamming_distance():
    assert comparison.hamming_distance("ff00", "ff00") == 0
    assert comparison.hamming_distance("ff00", "ff01") == 1
    assert comparison.hamming_distance("0000000000000000", "ffffffffffffffff") == 64
    assert comparison.hamming_distance(None, "ff") is None
    assert comparison.hamming_distance("zz", "ff") is None


def test_perceptual_hash_tolerates_resize_but_separates_different_images(client, services):
    big = make_image_bytes("PNG", size=(200, 150), color=(200, 40, 40))
    img = PILImage.open(io.BytesIO(big))
    small = _png(img.resize((100, 75)))
    different = make_image_bytes("PNG", size=(200, 150), color=(20, 200, 220), pattern=False)
    from app.core.image_validation import decode_isolated

    hashes = []
    for i, data in enumerate((big, small, different)):
        p = services.storage.root / "tmp" / f"{i}.png"
        p.write_bytes(data)
        hashes.append(decode_isolated(p, services.decode_limits)["perceptual_hash"])
    assert comparison.hamming_distance(hashes[0], hashes[1]) <= comparison.PERCEPTUAL_SIMILARITY_THRESHOLD
    assert comparison.hamming_distance(hashes[0], hashes[2]) > comparison.PERCEPTUAL_SIMILARITY_THRESHOLD


def test_registration_stores_perceptual_hash(client, services, registered):
    with services.session_factory() as db:
        assert len(db.get(Image, registered).perceptual_hash) == 16


# --- schema migration v2 -> v3 ----------------------------------------------------------------------------------


def test_migration_from_v2_preserves_data_and_backfills(tmp_path):
    settings = Settings(_env_file=None, storage_dir=tmp_path / "s", database_path=tmp_path / "d.db",
                        signing_key_path=tmp_path / "k.pem")
    with TestClient(create_app(settings)) as c:
        image_id = upload(c, make_image_bytes("PNG")).json()["image"]["id"]
    with sqlite3.connect(tmp_path / "d.db") as conn:  # turn it back into a Milestone 2 database
        conn.execute("ALTER TABLE images DROP COLUMN perceptual_hash")
        conn.execute("PRAGMA user_version = 2")
    with TestClient(create_app(settings)) as c:
        services = c.app.state.services
        with services.session_factory() as db:
            image = db.get(Image, image_id)
            assert image is not None and len(image.perceptual_hash) == 16
            assert db.execute(text("PRAGMA user_version")).scalar() == 3
        assert c.post(f"/api/integrity/verify-reference/{image_id}").json()["trusted"] is True

