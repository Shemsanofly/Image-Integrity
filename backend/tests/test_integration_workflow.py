"""End-to-end workflow from specification §13 ("Integration tests") and §17 (acceptance criteria).

Runs entirely through the public HTTP API, the way the frontend and a user would.
"""

from __future__ import annotations

import hashlib

from sqlalchemy import select, text

from app.models import AttackExperiment, Image
from tests.conftest import make_image_bytes


def test_complete_offensive_defensive_workflow(client, services):
    # 1. Register an original image (acceptance 1-2: fingerprint + signed reference).
    original = make_image_bytes("JPEG", size=(96, 64), color=(40, 90, 160), exif={0x013B: "Photographer"})
    reg = client.post("/api/images/register", files={"file": ("evidence.jpg", original, "image/jpeg")})
    assert reg.status_code == 201
    image = reg.json()["image"]
    image_id = image["id"]
    assert image["sha256"] == hashlib.sha256(original).hexdigest()
    assert client.post(f"/api/integrity/verify-reference/{image_id}").json()["trusted"] is True
    with services.session_factory() as db:
        original_path = services.storage.resolve(db.get(Image, image_id).file_path)

    # 2. The original verifies as AUTHENTIC (acceptance 12).
    authentic = client.post("/api/integrity/verify", files={"file": ("copy.jpg", original, "image/jpeg")}).json()
    assert authentic["classification"] == "AUTHENTIC"

    # 3. Controlled pixel manipulation in the offensive lab (acceptance 3-6).
    exp = client.post("/api/attacks/pixel", json={
        "image_id": image_id, "operation": "draw_rectangle",
        "parameters": {"x": 10, "y": 10, "width": 20, "height": 12, "color": [255, 0, 0]},
    }).json()
    assert exp["execution_status"] == "SUCCESS"
    assert exp["original_sha256"] == image["sha256"] != exp["modified_sha256"]
    with services.session_factory() as db:
        assert db.scalar(select(AttackExperiment).where(AttackExperiment.id == exp["id"])) is not None
    modified = client.get(exp["output"]["download_url"]).content
    assert hashlib.sha256(modified).hexdigest() == exp["modified_sha256"]

    # 4-5. Submit the modified image: reference identified, mismatch detected, MODIFIED with evidence (7-10).
    result = client.post("/api/integrity/verify", files={"file": ("modified.jpg", modified, "image/jpeg")}).json()
    assert result["classification"] == "MODIFIED"
    assert result["reference_image_id"] == image_id
    assert result["signature_status"] == "VALID"
    assert result["details"]["hash_comparison"]["match"] is False
    assert result["details"]["comparison"]["pixels"]["differing_pixels"] > 0
    assert client.get(result["links"]["difference_image"]).status_code == 200

    # 6-7. Metadata manipulation, verified again.
    meta_exp = client.post("/api/attacks/metadata", json={
        "image_id": image_id, "operation": "set_fields", "parameters": {"artist": "Someone Else"},
    }).json()
    meta_file = client.get(meta_exp["output"]["download_url"]).content
    meta_result = client.post("/api/integrity/verify", files={"file": ("m.jpg", meta_file, "image/jpeg")}).json()
    assert meta_result["classification"] == "MODIFIED"
    assert meta_result["details"]["comparison"]["pixels"]["differing_pixels"] == 0
    assert "EXIF:Artist" in meta_result["details"]["comparison"]["metadata_differences"]["changed"]

    # 8-9. An unregistered image is UNKNOWN (acceptance 13).
    stranger = make_image_bytes("PNG", size=(50, 50), color=(0, 200, 0), pattern=False)
    unknown = client.post("/api/integrity/verify", files={"file": ("new.png", stranger, "image/png")}).json()
    assert unknown["classification"] == "UNKNOWN"

    # 11. The original was never changed (acceptance 11).
    assert original_path.read_bytes() == original

    # 10-11. Alter the trusted reference without the key; signature verification fails (acceptance 14).
    with services.session_factory() as db:
        db.execute(text("UPDATE trusted_references SET canonical_record = replace(canonical_record, :old, :new) "
                        "WHERE image_id = :i"), {"old": '"width":96', "new": '"width":97', "i": image_id})
        db.commit()
    ref = client.post(f"/api/integrity/verify-reference/{image_id}").json()
    assert ref["trusted"] is False and ref["signature_status"] == "INVALID"
    untrusted = client.post("/api/integrity/verify", files={"file": ("copy.jpg", original, "image/jpeg")}).json()
    assert untrusted["classification"] == "REFERENCE_UNTRUSTED"

    # Every step left an auditable record.
    records = client.get("/api/integrity/records").json()
    assert records["total"] == 5
    assert {r["classification"] for r in records["items"]} == {"AUTHENTIC", "MODIFIED", "UNKNOWN", "REFERENCE_UNTRUSTED"}
    assert client.get("/api/attacks/experiments").json()["total"] == 2
