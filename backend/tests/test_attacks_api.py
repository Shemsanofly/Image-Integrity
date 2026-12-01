"""API tests for the offensive module: experiment records, version storage, original preservation."""

from __future__ import annotations

import hashlib
import os
import sqlite3
import stat

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import func, select

from app.core.config import Settings
from app.database.session import SchemaVersionError
from app.main import create_app
from app.models import AttackExperiment, AuditLog, Image, ImageVersion
from tests.conftest import make_image_bytes, upload

SPEC_RECORD_FIELDS = {
    "id", "original_image_id", "attack_type", "operation", "parameters", "original_sha256",
    "modified_sha256", "execution_status", "created_at", "output",
}


def register(client, fmt="PNG", color=(10, 20, 30), **kw) -> dict:
    data = make_image_bytes(fmt, color=color, **kw)
    resp = upload(client, data, filename=f"img.{fmt.lower()}")
    assert resp.status_code == 201, resp.text
    return {**resp.json()["image"], "bytes": data}


def attack(client, category, image_id, operation, parameters=None, **kw):
    return client.post(
        f"/api/attacks/{category}",
        json={"image_id": image_id, "operation": operation, "parameters": parameters or {}},
        **kw,
    )


def original_path(services, image_id):
    with services.session_factory() as db:
        return services.storage.resolve(db.get(Image, image_id).file_path)


# Every operation with parameters valid for a PNG or JPEG source.
ALL_ATTACKS = [
    ("pixel", "set_pixels", {"pixels": [{"x": 1, "y": 1, "color": [0, 0, 0]}]}),
    ("pixel", "draw_rectangle", {"x": 2, "y": 2, "width": 8, "height": 8}),
    ("pixel", "draw_circle", {"center_x": 20, "center_y": 20, "radius": 6}),
    ("pixel", "adjust_brightness", {"factor": 1.3}),
    ("pixel", "adjust_contrast", {"factor": 0.7}),
    ("pixel", "adjust_saturation", {"factor": 0.2}),
    ("pixel", "add_noise", {"amplitude": 15, "seed": 3}),
    ("transform", "crop", {"x": 0, "y": 0, "width": 30, "height": 20}),
    ("transform", "resize", {"scale": 0.5}),
    ("transform", "rotate", {"angle": 90}),
    ("transform", "flip_horizontal", {}),
    ("transform", "flip_vertical", {}),
    ("metadata", "set_fields", {"artist": "Mallory", "description": "edited"}),
    ("metadata", "remove_metadata", {}),
    ("compression", "jpeg_recompress", {"quality": 40}),
    ("compression", "convert_format", {"target_format": "PNG"}),
    ("binary", "modify_byte", {"offset": 200}),
    ("binary", "truncate", {"keep_fraction": 0.4}),
    ("binary", "corrupt", {"byte_count": 40, "seed": 11}),
]


def test_catalogue(client):
    body = client.get("/api/attacks").json()
    cats = {c["category"]: c for c in body["categories"]}
    assert set(cats) == {"pixel", "transform", "replace", "metadata", "compression", "binary"}
    assert cats["pixel"]["endpoint"] == "/api/attacks/pixel"
    noise = next(o for o in cats["pixel"]["operations"] if o["name"] == "add_noise")
    assert "seed" in noise["parameters_schema"]["properties"]
    assert isinstance(body["exiftool_available"], bool)


def test_pixel_attack_creates_experiment_and_version(client, services):
    img = register(client)
    resp = attack(client, "pixel", img["id"], "set_pixels", {"pixels": [{"x": 5, "y": 5, "color": [1, 2, 3]}]})
    assert resp.status_code == 201, resp.text
    exp = resp.json()
    assert SPEC_RECORD_FIELDS <= set(exp)
    assert exp["attack_type"] == "pixel" and exp["operation"] == "set_pixels"
    assert exp["parameters"]["pixels"][0]["color"] == [1, 2, 3]
    assert exp["original_sha256"] == img["sha256"]
    assert exp["modified_sha256"] != img["sha256"] and exp["hash_changed"] is True
    assert exp["execution_status"] == "SUCCESS" and exp["error_message"] is None
    assert exp["result_details"]["output_decodable"] is True
    assert exp["output"]["is_decodable"] is True and exp["output"]["image_format"] == "PNG"

    out = client.get(exp["output"]["download_url"])
    assert out.status_code == 200 and out.headers["content-type"] == "image/png"
    assert hashlib.sha256(out.content).hexdigest() == exp["modified_sha256"]

    with services.session_factory() as db:
        version = db.scalar(select(ImageVersion).where(ImageVersion.experiment_id == exp["id"]))
        assert version.file_path.startswith("versions/")
        assert version.original_image_id == img["id"]
        audit = db.scalars(select(AuditLog).where(AuditLog.entity_id == exp["id"])).all()
        assert [a.event_type for a in audit] == ["ATTACK_EXECUTED"]

    versions = client.get(f"/api/images/{img['id']}/versions").json()
    assert len(versions) == 1 and versions[0]["operation"] == "set_pixels"
    assert versions[0]["content_url"] == exp["output"]["download_url"]
    assert client.get(f"/api/images/{img['id']}").json()["version_count"] == 1


def test_every_attack_preserves_original_byte_for_byte(client, services):
    png = register(client, "PNG", exif={0x013B: "Alice"})
    jpeg = register(client, "JPEG", color=(90, 10, 10), exif={0x013B: "Alice"})
    paths = {i["id"]: original_path(services, i["id"]) for i in (png, jpeg)}
    statuses = []
    for category, operation, params in ALL_ATTACKS:
        for img in (png, jpeg):
            resp = attack(client, category, img["id"], operation, params)
            assert resp.status_code == 201, (operation, resp.text)
            statuses.append(resp.json()["execution_status"])
            assert paths[img["id"]].read_bytes() == img["bytes"], f"original changed by {operation}"
    replacement = attack(client, "replace", png["id"], "replace", {"replacement_image_id": jpeg["id"]})
    assert replacement.status_code == 201
    for img in (png, jpeg):
        assert paths[img["id"]].read_bytes() == img["bytes"]
        assert hashlib.sha256(paths[img["id"]].read_bytes()).hexdigest() == img["sha256"]
        if os.name == "posix":
            assert stat.S_IMODE(paths[img["id"]].stat().st_mode) & 0o222 == 0
    assert {"SUCCESS", "CORRUPTED_OUTPUT", "FAILED"} <= set(statuses)
    # Originals directory still holds exactly the two registered files
    assert len(list((services.storage.root / "originals").iterdir())) == 2


def test_replace_records_both_ids(client):
    a = register(client, "PNG", color=(1, 1, 1))
    b = register(client, "JPEG", color=(200, 1, 1))
    exp = attack(client, "replace", a["id"], "replace", {"replacement_image_id": b["id"]}).json()
    assert exp["original_image_id"] == a["id"] and exp["replacement_image_id"] == b["id"]
    assert exp["modified_sha256"] == b["sha256"]
    assert exp["parameters"] == {"replacement_image_id": b["id"]}
    assert exp["result_details"]["replacement_sha256"] == b["sha256"]


def test_replace_with_self_or_unknown(client):
    a = register(client)
    same = attack(client, "replace", a["id"], "replace", {"replacement_image_id": a["id"]}).json()
    assert same["execution_status"] == "FAILED"
    missing = attack(client, "replace", a["id"], "replace",
                     {"replacement_image_id": "00000000-0000-4000-8000-000000000000"})
    assert missing.status_code == 404


def test_metadata_attack_changes_hash_not_pixels(client):
    img = register(client, "JPEG", exif={0x010E: "Original"})
    exp = attack(client, "metadata", img["id"], "set_fields", {"description": "Forged"}).json()
    assert exp["execution_status"] == "SUCCESS" and exp["hash_changed"] is True
    assert exp["result_details"]["reencoded"] is False
    assert exp["result_details"]["method"] == "lossless JPEG segment rewrite"


def test_binary_truncation_recorded_as_corrupted_output(client):
    img = register(client)
    exp = attack(client, "binary", img["id"], "truncate", {"keep_bytes": 40}).json()
    assert exp["execution_status"] == "CORRUPTED_OUTPUT"
    assert exp["output"]["is_decodable"] is False and exp["output"]["image_format"] is None
    assert exp["result_details"]["output_decodable"] is False
    out = client.get(exp["output"]["download_url"])
    assert out.status_code == 200
    assert out.headers["content-type"] == "application/octet-stream"
    assert out.headers["content-disposition"].startswith("attachment")
    assert out.content == img["bytes"][:40]


def test_noise_seed_recorded_and_reproducible(client):
    img = register(client)
    first = attack(client, "pixel", img["id"], "add_noise", {"amplitude": 30}).json()
    seed = first["parameters"]["seed"]
    assert isinstance(seed, int)
    second = attack(client, "pixel", img["id"], "add_noise", {"amplitude": 30, "seed": seed}).json()
    assert second["modified_sha256"] == first["modified_sha256"]


def test_identical_output_is_reported_honestly(client):
    img = register(client, "JPEG")  # no metadata to remove
    exp = attack(client, "metadata", img["id"], "remove_metadata").json()
    assert exp["hash_changed"] is False
    assert exp["result_details"]["identical_to_original"] is True


@pytest.mark.parametrize(
    ("category", "operation", "parameters"),
    [
        ("pixel", "no_such_operation", {}),
        ("pixel", "adjust_brightness", {}),  # missing factor
        ("pixel", "adjust_brightness", {"factor": 99}),  # out of range
        ("pixel", "adjust_brightness", {"factor": 1.2, "unexpected": 1}),  # unknown field
        ("transform", "resize", {"width": 10}),
        ("binary", "truncate", {"keep_bytes": 1, "keep_fraction": 0.5}),
        ("metadata", "set_fields", {"artist": "line\nbreak"}),
        ("compression", "convert_format", {"target_format": "SVG"}),
        ("replace", "replace", {"replacement_image_id": "not-a-uuid"}),
    ],
)
def test_invalid_requests_return_422_and_record_nothing(client, services, category, operation, parameters):
    img = register(client)
    resp = attack(client, category, img["id"], operation, parameters)
    assert resp.status_code == 422
    assert resp.json()["error"]["code"] == "invalid_attack_parameters"
    with services.session_factory() as db:
        assert db.scalar(select(func.count()).select_from(AttackExperiment)) == 0


def test_unknown_category_and_image(client):
    img = register(client)
    assert attack(client, "nuclear", img["id"], "x").status_code == 422
    missing = attack(client, "pixel", "00000000-0000-4000-8000-000000000000", "adjust_brightness", {"factor": 2})
    assert missing.status_code == 404


def test_precondition_failure_recorded_as_failed(client, services):
    img = register(client)
    resp = attack(client, "transform", img["id"], "crop", {"x": 500, "y": 0, "width": 5, "height": 5})
    assert resp.status_code == 201
    exp = resp.json()
    assert exp["execution_status"] == "FAILED"
    assert "exceeds" in exp["error_message"]
    assert exp["modified_sha256"] is None and exp["output"] is None and exp["hash_changed"] is None
    assert client.get(f"/api/attacks/experiments/{exp['id']}/output").status_code == 404
    assert list((services.storage.root / "versions").iterdir()) == []


def test_tampered_original_on_disk_is_detected(client, services):
    img = register(client)
    path = original_path(services, img["id"])
    os.chmod(path, 0o644)
    path.write_bytes(img["bytes"][:-1] + b"\x00")  # someone altered the trusted store
    exp = attack(client, "pixel", img["id"], "adjust_brightness", {"factor": 1.2}).json()
    assert exp["execution_status"] == "FAILED"
    assert "no longer matches" in exp["error_message"]
    with services.session_factory() as db:
        events = {a.event_type for a in db.scalars(select(AuditLog)).all()}
    assert "ORIGINAL_INTEGRITY_FAILURE" in events


def test_list_and_filter_experiments(client):
    a = register(client, color=(1, 2, 3))
    b = register(client, color=(4, 5, 6))
    attack(client, "pixel", a["id"], "adjust_brightness", {"factor": 1.5})
    attack(client, "binary", a["id"], "truncate", {"keep_bytes": 10})
    attack(client, "transform", b["id"], "flip_vertical")
    assert client.get("/api/attacks/experiments").json()["total"] == 3
    assert client.get("/api/attacks/experiments", params={"image_id": a["id"]}).json()["total"] == 2
    assert client.get("/api/attacks/experiments", params={"attack_type": "binary"}).json()["total"] == 1
    corrupted = client.get("/api/attacks/experiments", params={"execution_status": "CORRUPTED_OUTPUT"}).json()
    assert corrupted["total"] == 1 and corrupted["items"][0]["operation"] == "truncate"
    one = corrupted["items"][0]
    assert client.get(f"/api/attacks/experiments/{one['id']}").json()["id"] == one["id"]
    assert client.get("/api/attacks/experiments/00000000-0000-4000-8000-000000000000").status_code == 404
    assert client.get("/api/attacks/experiments", params={"attack_type": "bogus"}).status_code == 422


def test_output_size_limit(tmp_path):
    settings = Settings(_env_file=None, storage_dir=tmp_path / "s", database_path=tmp_path / "d.db",
                        signing_key_path=tmp_path / "k.pem", max_attack_output_bytes=500)
    with TestClient(create_app(settings)) as c:
        img = register(c)
        exp = attack(c, "compression", img["id"], "convert_format", {"target_format": "BMP"}).json()
        assert exp["execution_status"] == "FAILED" and "limit" in exp["error_message"]


def test_attacks_require_token_when_configured(tmp_path):
    settings = Settings(_env_file=None, storage_dir=tmp_path / "s", database_path=tmp_path / "d.db",
                        signing_key_path=tmp_path / "k.pem", api_token="tok")
    with TestClient(create_app(settings)) as c:
        auth = {"Authorization": "Bearer tok"}
        data = make_image_bytes("PNG")
        image_id = upload(c, data, headers=auth).json()["image"]["id"]
        assert attack(c, "pixel", image_id, "adjust_brightness", {"factor": 2}).status_code == 401
        assert attack(c, "pixel", image_id, "adjust_brightness", {"factor": 2}, headers=auth).status_code == 201


def test_responses_do_not_expose_storage_paths(client, services):
    img = register(client)
    exp = attack(client, "pixel", img["id"], "adjust_brightness", {"factor": 2}).json()
    for r in (client.get(f"/api/attacks/experiments/{exp['id']}"), client.get("/api/attacks/experiments"),
              client.get(f"/api/images/{img['id']}/versions")):
        assert str(services.storage.root) not in r.text
        assert "versions/" not in r.text.replace("/versions\"", "")


def test_outdated_database_schema_refuses_to_start(tmp_path):
    db_path = tmp_path / "old.db"
    with sqlite3.connect(db_path) as conn:  # simulate a Milestone 1 database (user_version 0)
        conn.execute("CREATE TABLE images (id TEXT PRIMARY KEY)")
    settings = Settings(_env_file=None, storage_dir=tmp_path / "s", database_path=db_path,
                        signing_key_path=tmp_path / "k.pem")
    with pytest.raises(SchemaVersionError, match="reset_dev_data"):
        create_app(settings)
