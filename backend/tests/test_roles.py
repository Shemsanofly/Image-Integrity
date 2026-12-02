"""Role separation: attacker (red team), defender (blue team), admin (instructor), and local-lab mode."""

from __future__ import annotations

import pytest
from fastapi.testclient import TestClient
from pydantic import ValidationError

from app.core.config import Settings
from app.main import create_app
from tests.conftest import make_image_bytes

TOKENS = {"admin": "admin-token-1", "attacker": "red-token-2", "defender": "blue-token-3"}
NIL = "00000000-0000-4000-8000-000000000000"


def auth(role: str | None) -> dict[str, str]:
    return {"Authorization": f"Bearer {TOKENS[role]}"} if role else {}


@pytest.fixture
def enforced(tmp_path):
    settings = Settings(_env_file=None, storage_dir=tmp_path / "s", database_path=tmp_path / "d.db",
                        signing_key_path=tmp_path / "k.pem", api_token=TOKENS["admin"],
                        attacker_token=TOKENS["attacker"], defender_token=TOKENS["defender"])
    with TestClient(create_app(settings)) as c:
        image_id = c.post("/api/images/register", files={"file": ("a.png", make_image_bytes("PNG"), "image/png")},
                          headers=auth("defender")).json()["image"]["id"]
        c.image_id = image_id  # type: ignore[attr-defined]
        yield c


def _requests(image_id: str):
    """(description, side, method, path, kwargs). side: shared | attacker | defender | public."""
    png = make_image_bytes("PNG", color=(9, 9, 9))
    return [
        ("health", "public", "GET", "/api/health", {}),
        ("public key", "public", "GET", "/api/keys/public", {}),
        ("whoami", "public", "GET", "/api/auth/whoami", {}),
        ("system info", "shared", "GET", "/api/system/info", {}),
        ("list images", "shared", "GET", "/api/images", {}),
        ("image detail", "shared", "GET", f"/api/images/{image_id}", {}),
        ("image content", "shared", "GET", f"/api/images/{image_id}/content", {}),
        ("image versions", "attacker", "GET", f"/api/images/{image_id}/versions", {}),
        ("summary", "shared", "GET", "/api/reports/summary", {}),
        ("register", "defender", "POST", "/api/images/register", {"files": {"file": ("b.png", png, "image/png")}}),
        ("verify", "defender", "POST", "/api/integrity/verify", {"files": {"file": ("c.png", png, "image/png")}}),
        ("verification records", "defender", "GET", "/api/integrity/records", {}),
        ("verify reference", "defender", "POST", f"/api/integrity/verify-reference/{image_id}", {}),
        ("verification report", "defender", "GET", f"/api/reports/verification/{NIL}", {}),
        ("verifications csv", "defender", "GET", "/api/reports/export/verifications.csv", {}),
        ("attack catalogue", "attacker", "GET", "/api/attacks", {}),
        ("run attack", "attacker", "POST", "/api/attacks/pixel",
         {"json": {"image_id": image_id, "operation": "adjust_brightness", "parameters": {"factor": 1.2}}}),
        ("experiments", "attacker", "GET", "/api/attacks/experiments", {}),
        ("experiment output", "attacker", "GET", f"/api/attacks/experiments/{NIL}/output", {}),
        ("experiment report", "attacker", "GET", f"/api/reports/experiments/{NIL}", {}),
        ("experiments csv", "attacker", "GET", "/api/reports/export/experiments.csv", {}),
    ]


def _allowed(side: str, role: str | None) -> bool:
    if side == "public":
        return True
    if role is None:
        return False
    if role == "admin" or side == "shared":
        return True
    return side == role


@pytest.mark.parametrize("role", [None, "attacker", "defender", "admin"])
def test_permission_matrix(enforced, role):
    for name, side, method, path, kwargs in _requests(enforced.image_id):
        resp = enforced.request(method, path, headers=auth(role), **kwargs)
        if _allowed(side, role):
            assert resp.status_code not in (401, 403), f"{role} should reach {name}: {resp.status_code}"
        elif role is None:
            assert resp.status_code == 401, f"anonymous should get 401 for {name}"
            assert resp.json()["error"]["code"] == "unauthorized"
        else:
            assert resp.status_code == 403, f"{role} should be forbidden from {name}: {resp.status_code}"
            assert resp.json()["error"]["code"] == "forbidden"


def test_wrong_token_is_401(enforced):
    assert enforced.get("/api/images", headers={"Authorization": "Bearer nope"}).status_code == 401
    assert enforced.get("/api/images", headers={"Authorization": f"Basic {TOKENS['admin']}"}).status_code == 401


@pytest.mark.parametrize(
    ("role", "attacker_ws", "defender_ws", "overview"),
    [(None, False, False, False), ("attacker", True, False, False), ("defender", False, True, False),
     ("admin", True, True, True)],
)
def test_whoami(enforced, role, attacker_ws, defender_ws, overview):
    me = enforced.get("/api/auth/whoami", headers=auth(role)).json()
    assert me["auth_enabled"] is True and me["roles_enforced"] is True
    assert me["authenticated"] is (role is not None)
    assert me["role"] == role
    assert (me["attacker_workspace"], me["defender_workspace"], me["overview"]) == (attacker_ws, defender_ws, overview)


def test_attacker_cannot_read_defender_records_and_vice_versa(enforced):
    v = enforced.post("/api/integrity/verify", headers=auth("defender"),
                      files={"file": ("x.png", make_image_bytes("PNG"), "image/png")}).json()
    assert enforced.get(f"/api/integrity/records/{v['id']}", headers=auth("attacker")).status_code == 403
    e = enforced.post("/api/attacks/pixel", headers=auth("attacker"), json={
        "image_id": enforced.image_id, "operation": "adjust_brightness", "parameters": {"factor": 1.3}}).json()
    assert enforced.get(f"/api/attacks/experiments/{e['id']}", headers=auth("defender")).status_code == 403
    assert enforced.get(f"/api/attacks/experiments/{e['id']}/output", headers=auth("defender")).status_code == 403


def test_local_lab_mode_is_open_and_says_so(client):
    me = client.get("/api/auth/whoami").json()
    assert me == {"auth_enabled": False, "authenticated": True, "role": "lab", "attacker_workspace": True,
                  "defender_workspace": True, "overview": True, "roles_enforced": False}
    assert client.get("/api/attacks").status_code == 200
    assert client.get("/api/integrity/records").status_code == 200


def test_role_tokens_must_differ(tmp_path):
    with pytest.raises(ValidationError, match="different"):
        Settings(_env_file=None, storage_dir=tmp_path / "s", database_path=tmp_path / "d.db",
                 signing_key_path=tmp_path / "k.pem", attacker_token="same", defender_token="same")
    with pytest.raises(ValidationError, match="empty"):
        Settings(_env_file=None, storage_dir=tmp_path / "s", database_path=tmp_path / "d.db",
                 signing_key_path=tmp_path / "k.pem", attacker_token="")


def test_red_blue_exercise_without_lab_records(enforced):
    """The attacker hands over a file; the defender verifies it without access to the lab's records."""
    exp = enforced.post("/api/attacks/pixel", headers=auth("attacker"), json={
        "image_id": enforced.image_id, "operation": "draw_rectangle",
        "parameters": {"x": 2, "y": 2, "width": 6, "height": 6}}).json()
    tampered = enforced.get(exp["output"]["download_url"], headers=auth("attacker")).content

    blind = enforced.post("/api/integrity/verify", headers=auth("defender"),
                          files={"file": ("received.png", tampered, "image/png")},
                          data={"use_lab_records": "false"}).json()
    assert blind["classification"] == "UNKNOWN"  # a real recipient cannot link it without knowing the original
    assert blind["details"]["lab_records_used"] is False
    assert blind["details"]["similar_registered_images"][0]["image_id"] == enforced.image_id  # hint only

    expected = enforced.post("/api/integrity/verify", headers=auth("defender"),
                             files={"file": ("received.png", tampered, "image/png")},
                             data={"use_lab_records": "false", "reference_image_id": enforced.image_id}).json()
    assert expected["classification"] == "MODIFIED"

    # Even if the defender asks for lab records, the server refuses to use them on its behalf ...
    asked = enforced.post("/api/integrity/verify", headers=auth("defender"),
                          files={"file": ("received.png", tampered, "image/png")},
                          data={"use_lab_records": "true"}).json()
    assert asked["classification"] == "UNKNOWN" and asked["details"]["lab_records_used"] is False
    # ... while the instructor (admin) may use them.
    with_lab = enforced.post("/api/integrity/verify", headers=auth("admin"),
                             files={"file": ("received.png", tampered, "image/png")}).json()
    assert with_lab["classification"] == "MODIFIED"
    assert with_lab["details"]["reference"]["resolution"] == "lab_version"


def test_each_side_sees_only_its_own_summary_and_activity(enforced):
    enforced.post("/api/attacks/pixel", headers=auth("attacker"), json={
        "image_id": enforced.image_id, "operation": "adjust_brightness", "parameters": {"factor": 1.4}})
    enforced.post("/api/integrity/verify", headers=auth("defender"),
                  files={"file": ("y.png", make_image_bytes("PNG", color=(4, 4, 4)), "image/png")})
    red = enforced.get("/api/reports/summary", headers=auth("attacker")).json()
    blue = enforced.get("/api/reports/summary", headers=auth("defender")).json()
    full = enforced.get("/api/reports/summary", headers=auth("admin")).json()
    assert red["totals"]["attack_experiments"] == 1 and red["verification_classifications"] is None
    assert {a["event_type"] for a in red["recent_activity"]} == {"ATTACK_EXECUTED"}
    assert blue["attack_categories"] is None and blue["totals"]["attack_experiments"] is None
    assert blue["verification_classifications"]["UNKNOWN"] == 1
    assert not any(a["event_type"].startswith("ATTACK") for a in blue["recent_activity"])
    assert full["totals"]["attack_experiments"] == 1 and full["totals"]["verification_attempts"] == 1


def test_defender_does_not_see_attack_versions(enforced):
    enforced.post("/api/attacks/pixel", headers=auth("attacker"), json={
        "image_id": enforced.image_id, "operation": "adjust_brightness", "parameters": {"factor": 1.4}})
    assert enforced.get(f"/api/images/{enforced.image_id}", headers=auth("defender")).json()["version_count"] is None
    assert enforced.get(f"/api/images/{enforced.image_id}", headers=auth("attacker")).json()["version_count"] == 1


def test_summary_scope_narrows_but_never_widens(enforced, client):
    # Local-lab mode: the defender workspace asks for the defensive side only and gets no attack activity.
    image_id = client.post("/api/images/register", files={"file": ("z.png", make_image_bytes("PNG"), "image/png")}).json()["image"]["id"]
    client.post("/api/attacks/pixel", json={"image_id": image_id, "operation": "adjust_brightness", "parameters": {"factor": 1.2}})
    blue = client.get("/api/reports/summary", params={"scope": "defense"}).json()
    assert blue["attack_categories"] is None
    assert not any(a["event_type"].startswith("ATTACK") for a in blue["recent_activity"])
    red = client.get("/api/reports/summary", params={"scope": "attacks"}).json()
    assert red["verification_classifications"] is None
    assert {a["event_type"] for a in red["recent_activity"]} == {"ATTACK_EXECUTED"}
    # Enforced roles: an attacker cannot widen to the defensive side.
    assert enforced.get("/api/reports/summary", params={"scope": "defense"}, headers=auth("attacker")).status_code == 403
    assert enforced.get("/api/reports/summary", params={"scope": "all"}, headers=auth("attacker")).json()[
        "verification_classifications"] is None
