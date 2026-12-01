"""Reports, exports and system information (specification §10 "Reports", §11 dashboard/reports)."""

from __future__ import annotations

import csv
import io

from app.services.reports import csv_safe
from tests.conftest import make_image_bytes, upload


def _setup(client):
    data = make_image_bytes("PNG", color=(10, 20, 30))
    image_id = upload(client, data, filename="orig.png").json()["image"]["id"]
    exp = client.post("/api/attacks/pixel", json={
        "image_id": image_id, "operation": "draw_rectangle", "parameters": {"x": 1, "y": 1, "width": 5, "height": 5},
    }).json()
    failed = client.post("/api/attacks/transform", json={
        "image_id": image_id, "operation": "crop", "parameters": {"x": 999, "y": 0, "width": 1, "height": 1},
    }).json()
    output = client.get(exp["output"]["download_url"]).content
    modified = client.post("/api/integrity/verify", files={"file": ("mod.png", output, "image/png")}).json()
    authentic = client.post("/api/integrity/verify", files={"file": ("copy.png", data, "image/png")}).json()
    unknown = client.post("/api/integrity/verify", files={
        "file": ("=cmd|calc!A1<img src=x onerror=alert(1)>.png", make_image_bytes("PNG", color=(1, 1, 1)), "image/png")}).json()
    return image_id, exp, failed, modified, authentic, unknown


def test_summary_counts(client):
    _setup(client)
    s = client.get("/api/reports/summary").json()
    assert s["totals"] == {"registered_images": 1, "image_versions": 1, "attack_experiments": 2,
                           "verification_attempts": 3}
    assert s["verification_classifications"] == {"AUTHENTIC": 1, "MODIFIED": 1, "UNKNOWN": 1,
                                                 "REFERENCE_UNTRUSTED": 0, "INVALID_FILE": 0}
    assert s["experiment_statuses"] == {"SUCCESS": 1, "CORRUPTED_OUTPUT": 0, "FAILED": 1}
    cats = {c["category"]: c for c in s["attack_categories"]}
    assert len(cats) == 6
    assert cats["pixel"]["success"] == 1 and cats["transform"]["failed"] == 1 and cats["binary"]["total"] == 0
    events = [a["event_type"] for a in s["recent_activity"]]
    assert events[0] == "VERIFICATION_PERFORMED" and "IMAGE_REGISTERED" in events
    assert any("not a malware scanner" in n for n in s["notes"])


def test_summary_empty_database(client):
    s = client.get("/api/reports/summary").json()
    assert s["totals"]["registered_images"] == 0
    assert all(v == 0 for v in s["verification_classifications"].values())


def test_experiment_report_links_verifications(client):
    image_id, exp, *_ = _setup(client)
    report = client.get(f"/api/reports/experiments/{exp['id']}").json()
    assert report["report_type"] == "attack_experiment"
    assert report["experiment"]["id"] == exp["id"]
    assert report["original_image"]["id"] == image_id
    assert [v["classification"] for v in report["verifications_of_output"]] == ["MODIFIED"]


def test_verification_report_links_experiment(client):
    _, exp, _, modified, *_ = _setup(client)
    report = client.get(f"/api/reports/verification/{modified['id']}").json()
    assert report["verification"]["classification"] == "MODIFIED"
    assert report["reference_image"]["id"] == modified["reference_image_id"]
    assert [e["id"] for e in report["related_experiments"]] == [exp["id"]]


def test_html_reports_are_self_contained_and_escaped(client):
    _, exp, _, modified, _, unknown = _setup(client)
    html_resp = client.get(f"/api/reports/verification/{modified['id']}", params={"format": "html"})
    assert html_resp.status_code == 200
    assert html_resp.headers["content-type"].startswith("text/html")
    csp = html_resp.headers["content-security-policy"]
    assert "default-src 'none'" in csp and "img-src data:" in csp and "script" not in csp
    body = html_resp.text
    assert "MODIFIED" in body and "<script" not in body.lower()
    assert body.count("data:image/png;base64,") == 3  # reference, submission, difference
    assert "http://" not in body and "src=\"/" not in body  # no external or API resources

    hostile = client.get(f"/api/reports/verification/{unknown['id']}", params={"format": "html"}).text
    assert "=cmd|calc!A1&lt;img src=x onerror=alert(1)&gt;.png" in hostile and "<img src=x" not in hostile  # escaped

    exp_html = client.get(f"/api/reports/experiments/{exp['id']}", params={"format": "html", "download": True})
    assert exp_html.headers["content-disposition"].startswith("attachment")
    assert exp_html.text.count("data:image/png;base64,") == 2


def test_report_404s_and_bad_format(client):
    missing = "00000000-0000-4000-8000-000000000000"
    assert client.get(f"/api/reports/experiments/{missing}").status_code == 404
    assert client.get(f"/api/reports/verification/{missing}").status_code == 404
    _, exp, *_ = _setup(client)
    assert client.get(f"/api/reports/experiments/{exp['id']}", params={"format": "pdf"}).status_code == 422


def test_csv_exports(client):
    _, exp, failed, *_ = _setup(client)
    resp = client.get("/api/reports/export/experiments.csv")
    assert resp.headers["content-type"].startswith("text/csv")
    assert resp.headers["content-disposition"] == 'attachment; filename="experiments.csv"'
    rows = list(csv.DictReader(io.StringIO(resp.text)))
    assert {r["experiment_id"] for r in rows} == {exp["id"], failed["id"]}
    by_id = {r["experiment_id"]: r for r in rows}
    assert by_id[exp["id"]]["hash_changed"] == "True" and by_id[failed["id"]]["execution_status"] == "FAILED"

    vrows = list(csv.DictReader(io.StringIO(client.get("/api/reports/export/verifications.csv").text)))
    assert sorted(r["classification"] for r in vrows) == ["AUTHENTIC", "MODIFIED", "UNKNOWN"]
    hostile = next(r for r in vrows if r["classification"] == "UNKNOWN")
    assert hostile["submitted_filename"].startswith("'=")  # formula neutralised


def test_csv_safe():
    assert csv_safe("=1+1") == "'=1+1"
    assert csv_safe("+cmd") == "'+cmd"
    assert csv_safe("-2") == "'-2"
    assert csv_safe("@SUM(A1)") == "'@SUM(A1)"
    assert csv_safe("photo.png") == "photo.png"
    assert csv_safe(None) == ""
    assert csv_safe({"b": 1, "a": 2}) == '{"a": 2, "b": 1}'


def test_system_info_has_no_secrets_or_paths(client, services):
    info = client.get("/api/system/info").json()
    assert info["schema_version"] == 3
    assert info["signing_key_id"] == services.signer.key_id
    assert info["supported_formats"] == ["JPEG", "PNG", "GIF", "WEBP", "BMP", "TIFF"]
    text = str(info)
    assert str(services.storage.root) not in text and "PRIVATE" not in text
