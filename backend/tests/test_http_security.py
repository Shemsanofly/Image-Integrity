import pytest
from fastapi.testclient import TestClient
from sqlalchemy import inspect, text
from sqlalchemy.exc import IntegrityError

from app.core.config import Settings
from app.main import create_app
from app.models import AttackExperiment, Image
from app.models._common import utcnow
from tests.conftest import make_image_bytes, upload


def test_health_and_security_headers(client):
    resp = client.get("/api/health")
    assert resp.status_code == 200
    body = resp.json()
    assert body["status"] == "ok"
    assert body["auth_enabled"] is False
    assert resp.headers["x-content-type-options"] == "nosniff"
    assert resp.headers["x-frame-options"] == "DENY"
    assert "default-src 'none'" in resp.headers["content-security-policy"]


def test_cors_allows_dev_frontend_only(client):
    ok = client.get("/api/health", headers={"Origin": "http://localhost:5173"})
    assert ok.headers.get("access-control-allow-origin") == "http://localhost:5173"
    other = client.get("/api/health", headers={"Origin": "http://evil.example"})
    assert "access-control-allow-origin" not in other.headers


def test_declared_content_length_over_limit_rejected_before_parsing(client, services):
    limit = services.settings.max_upload_bytes + 1024 * 1024
    resp = client.post(
        "/api/images/register",
        content=b"x",
        headers={"Content-Length": str(limit + 1), "Content-Type": "multipart/form-data; boundary=x"},
    )
    assert resp.status_code == 413
    assert resp.json()["error"]["code"] == "upload_too_large"


def test_chunked_body_over_limit_rejected(client, services):
    limit = services.settings.max_upload_bytes + 1024 * 1024

    def body():
        chunk = b"a" * 65536
        for _ in range(limit // len(chunk) + 2):
            yield chunk

    resp = client.post(
        "/api/images/register", content=body(), headers={"Content-Type": "multipart/form-data; boundary=x"}
    )
    assert resp.status_code == 413
    assert resp.json()["error"]["code"] == "upload_too_large"


@pytest.fixture
def secured_client(tmp_path):
    settings = Settings(
        _env_file=None,
        storage_dir=tmp_path / "s",
        database_path=tmp_path / "d.db",
        signing_key_path=tmp_path / "k.pem",
        api_token="s3cret-token",
    )
    with TestClient(create_app(settings)) as c:
        yield c


def test_api_token_protects_registration(secured_client):
    data = make_image_bytes("PNG")
    assert upload(secured_client, data).status_code == 401
    assert upload(secured_client, data, headers={"Authorization": "Bearer wrong"}).status_code == 401
    ok = upload(secured_client, data, headers={"Authorization": "Bearer s3cret-token"})
    assert ok.status_code == 201
    # With role tokens configured, role-specific reads need a token too; health stays public.
    assert secured_client.get("/api/images").status_code == 401
    assert secured_client.get("/api/images", headers={"Authorization": "Bearer s3cret-token"}).status_code == 200
    assert secured_client.get("/api/health").json()["auth_enabled"] is True


def test_full_schema_created_with_foreign_keys(services):
    engine = services.session_factory.kw["bind"]
    tables = set(inspect(engine).get_table_names())
    assert {
        "images",
        "trusted_references",
        "image_versions",
        "attack_experiments",
        "verification_records",
        "audit_logs",
    } <= tables
    with engine.connect() as conn:
        assert conn.execute(text("PRAGMA foreign_keys")).scalar() == 1


def test_foreign_key_and_check_constraints_enforced(services):
    with services.session_factory() as db:
        db.add(
            AttackExperiment(
                original_image_id="00000000-0000-4000-8000-000000000000",
                attack_type="pixel",
                operation="x",
                parameters={},
                original_sha256="a" * 64,
                execution_status="SUCCESS",
            )
        )
        with pytest.raises(IntegrityError):
            db.commit()
        db.rollback()

        db.add(
            Image(
                original_filename="x",
                stored_filename="y",
                file_path="originals/y",
                sha256="short",
                file_size=1,
                mime_type="image/png",
                image_format="PNG",
                width=1,
                height=1,
                registered_at=utcnow(),
            )
        )
        with pytest.raises(IntegrityError):
            db.commit()


def test_unhandled_errors_return_generic_message(client, monkeypatch):
    from app.services import registration

    def boom(*_a, **_k):
        raise RuntimeError("/secret/internal/path exploded")

    monkeypatch.setattr(registration, "validate_image_file", boom)
    no_raise = TestClient(client.app, raise_server_exceptions=False)
    resp = upload(no_raise, make_image_bytes("PNG", color=(3, 3, 3)))
    assert resp.status_code == 500
    assert resp.json()["error"]["code"] == "internal_error"
    assert "/secret" not in resp.text
