"""Controlled evaluation of the Image Integrity system.

The harness drives the real application through its HTTP API (FastAPI TestClient, in-process, so no network
latency is included) against throwaway data directories. Ground truth is decided by the harness itself by
comparing bytes, never by asking the system.

Phases
 1. Register the registered part of the dataset (instance A).
 2. Run the attack battery on every registered image (instance A); keep every output.
 3. Build the labelled sample set:
      attack outputs          tampered iff bytes differ from the original
      unchanged copies        byte-identical (exact copy; renamed copy with a generic content type)
      lossless re-encodes     pixel-identical but byte-different files (made outside the lab)
      unregistered images     never registered
 4. Verify every sample in three modes:
      A "explicit"     with the expected original as reference_image_id (primary metrics)
      B "automatic"    no reference, inside the lab (lab records may link outputs to originals)
      C "outside-lab"  no reference, on a fresh instance B where only the originals are registered
 5. Tamper with trusted references in instance A's database (no private key) and re-verify.
 6. Timing: verification processing time, SHA-256 time, hashing micro-benchmark.
"""

from __future__ import annotations

import base64
import csv
import io
import json
import os
import platform
import shutil
import sqlite3
import subprocess
import tempfile
import time
import warnings
from collections import Counter, defaultdict
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import PIL
from fastapi.testclient import TestClient
from PIL import Image

from app.core.config import Settings
from app.core.hashing import sha256_bytes
from app.core.image_validation import SUPPORTED_FORMATS
from app.defensive.reference import canonical_json, sign_reference
from app.defensive.signing import ReferenceSigner
from app.main import create_app
from evaluation import dataset as ds
from evaluation import metrics as m
from evaluation.battery import BATTERY

SIZE_BUCKETS = [(0, 100_000, "< 100 KB"), (100_000, 1_000_000, "100 KB – 1 MB"),
                (1_000_000, 5_000_000, "1 – 5 MB"), (5_000_000, 10**12, "> 5 MB")]


@dataclass
class Config:
    out_dir: Path
    seed: int = 20261202
    registered: int = 24
    unregistered: int = 12
    quick: bool = False
    images_dir: Path | None = None
    outside_lab: bool = True
    tamper_subset: int = 6
    benchmark_sizes_mb: tuple[int, ...] = (1, 8, 32)
    battery_labels: tuple[str, ...] | None = None  # restrict the battery (tests); None = all variants


@dataclass
class Sample:
    sample_id: str
    kind: str  # attack_output | unchanged_copy | lossless_reencode | unregistered
    original_name: str | None  # the registered image this file claims to be (None for unregistered)
    data: bytes
    filename: str
    tampered: bool
    decodes: bool
    category: str = ""
    operation: str = ""
    label: str = ""
    replacement_of: str | None = None  # name of the registered image whose bytes these are (replacement)
    notes: list[str] = field(default_factory=list)


def decodes(data: bytes) -> bool:
    """Independent decodability oracle (evaluation process, allow-listed formats, full decode).

    It decodes deliberately corrupted files, so Pillow's warnings about them are expected and suppressed.
    """
    try:
        with warnings.catch_warnings():
            warnings.simplefilter("ignore")
            return _decodes(data)
    except Exception:  # noqa: BLE001
        return False


def _decodes(data: bytes) -> bool:
    try:
        with Image.open(io.BytesIO(data), formats=list(SUPPORTED_FORMATS)) as probe:
            probe.verify()
        with Image.open(io.BytesIO(data), formats=list(SUPPORTED_FORMATS)) as img:
            img.load()
        return True
    except Exception:  # noqa: BLE001
        return False


def _settings(root: Path) -> Settings:
    return Settings(
        _env_file=None, environment="evaluation", storage_dir=root / "storage",
        database_path=root / "data" / "eval.db", signing_key_path=root / "keys" / "eval.pem",
        max_upload_bytes=50 * 1024 * 1024, max_image_pixels=50_000_000,
    )


def _environment() -> dict[str, Any]:
    cpu = "unknown"
    try:
        for line in Path("/proc/cpuinfo").read_text().splitlines():
            if line.startswith("model name"):
                cpu = line.split(":", 1)[1].strip()
                break
    except OSError:
        pass
    def _cmd(args: list[str]) -> str | None:
        try:
            return subprocess.run(args, capture_output=True, text=True, timeout=10, check=True).stdout.strip()
        except Exception:  # noqa: BLE001
            return None
    return {
        "platform": platform.platform(), "python": platform.python_version(), "pillow": PIL.__version__,
        "cpu": cpu, "cpu_count": os.cpu_count(), "exiftool": _cmd(["exiftool", "-ver"]) if shutil.which("exiftool") else None,
        "git_commit": (_cmd(["git", "rev-parse", "--short", "HEAD"]) or "unknown")
        + ("+uncommitted-changes" if _cmd(["git", "status", "--porcelain"]) else ""),
        "client": "FastAPI TestClient (in-process; no network latency)",
    }


def _post_file(client, url: str, data: bytes, filename: str, content_type: str = "application/octet-stream", form=None):
    started = time.perf_counter()
    resp = client.post(url, files={"file": (filename, data, content_type)}, data=form)
    return resp, (time.perf_counter() - started) * 1000


class Evaluation:
    def __init__(self, config: Config) -> None:
        self.config = config
        self.work = Path(tempfile.mkdtemp(prefix="iis-eval-"))
        self.battery = [b for b in BATTERY if config.battery_labels is None or b.label in config.battery_labels]
        self.log: list[str] = []

    # -- helpers ---------------------------------------------------------------------------------------------
    def say(self, message: str) -> None:
        print(message, flush=True)
        self.log.append(message)

    # -- main ------------------------------------------------------------------------------------------------
    def run(self) -> dict[str, Any]:
        cfg = self.config
        started = time.perf_counter()
        images = (ds.load_directory(cfg.images_dir, seed=cfg.seed) if cfg.images_dir
                  else ds.generate(cfg.seed, cfg.registered, cfg.unregistered, quick=cfg.quick))
        registered = [i for i in images if i.role == "registered"]
        unregistered = [i for i in images if i.role == "unregistered"]
        if len(registered) < 2:
            raise SystemExit("Need at least two registered images (replacement attack).")
        self.say(f"Dataset: {len(registered)} registered + {len(unregistered)} unregistered images")

        try:
            with TestClient(create_app(_settings(self.work / "instance-a"))) as client_a:
                ids, registration_ms = self._register(client_a, registered)
                exiftool = client_a.get("/api/attacks").json()["exiftool_available"]
                attempts, outputs = self._attacks(client_a, registered, ids, exiftool)
                samples = self._build_samples(registered, unregistered, outputs)
                rows_a = self._verify_all(client_a, samples, ids, mode="A_explicit")
                rows_b = self._verify_all(client_a, samples, ids, mode="B_automatic")
                tamper = self._tamper_experiment(client_a, registered, unregistered, ids)
            rows_c: list[dict] = []
            if cfg.outside_lab:
                with TestClient(create_app(_settings(self.work / "instance-b"))) as client_b:
                    ids_b, _ = self._register(client_b, registered)
                    rows_c = self._verify_all(client_b, samples, ids_b, mode="C_outside_lab")
            benchmark = self._hash_benchmark()
        finally:
            shutil.rmtree(self.work, ignore_errors=True)

        result = self._metrics(images, attempts, rows_a, rows_b, rows_c, tamper, registration_ms, benchmark)
        result["run_seconds"] = round(time.perf_counter() - started, 1)
        self._write(result, attempts, rows_a + rows_b + rows_c, tamper)
        return result

    # -- phase 1 ---------------------------------------------------------------------------------------------
    def _register(self, client, registered: list[ds.SourceImage]) -> tuple[dict[str, str], list[float]]:
        ids: dict[str, str] = {}
        times: list[float] = []
        for img in registered:
            resp, ms = _post_file(client, "/api/images/register", img.data, img.name)
            if resp.status_code != 201:
                raise RuntimeError(f"Registration of {img.name} failed: {resp.status_code} {resp.text[:200]}")
            body = resp.json()["image"]
            if body["sha256"] != sha256_bytes(img.data):
                raise RuntimeError(f"Server fingerprint of {img.name} differs from the harness's own SHA-256")
            ids[img.name] = body["id"]
            times.append(ms)
        self.say(f"Registered {len(ids)} images")
        return ids, times

    # -- phase 2 ---------------------------------------------------------------------------------------------
    def _attacks(self, client, registered, ids, exiftool: bool):
        attempts: list[dict] = []
        outputs: list[tuple[ds.SourceImage, dict, dict, bytes]] = []
        for index, img in enumerate(registered):
            replacement = registered[(index + 1) % len(registered)]
            ctx = {"seed": self.config.seed + index, "size": len(img.data),
                   "replacement_id": ids[replacement.name], "exiftool_available": exiftool}
            for spec in self.battery:
                applicable = spec.applicable(img, ctx)
                resp = client.post(f"/api/attacks/{spec.category}", json={
                    "image_id": ids[img.name], "operation": spec.operation, "parameters": spec.params(img, ctx)})
                if resp.status_code != 201:
                    raise RuntimeError(f"{spec.label} on {img.name}: HTTP {resp.status_code} {resp.text[:200]}")
                exp = resp.json()
                row = {
                    "image": img.name, "format": img.format, "content": img.content, "label": spec.label,
                    "category": spec.category, "operation": spec.operation, "applicable": applicable,
                    "status": exp["execution_status"], "error": exp["error_message"] or "",
                    "hash_changed": exp["hash_changed"], "output_decodable": (exp["output"] or {}).get("is_decodable"),
                    "output_format": (exp["output"] or {}).get("image_format") or "",
                    "duration_ms": exp["result_details"].get("duration_ms"), "experiment_id": exp["id"],
                }
                attempts.append(row)
                if exp["output"]:
                    data = client.get(exp["output"]["download_url"]).content
                    if sha256_bytes(data) != exp["modified_sha256"]:
                        raise RuntimeError("Downloaded output does not match the recorded modified SHA-256")
                    outputs.append((img, spec.__dict__ | {"replacement": replacement.name}, row, data))
        self.say(f"Executed {len(attempts)} attack attempts ({len(outputs)} produced an output)")
        return attempts, outputs

    # -- phase 3 ---------------------------------------------------------------------------------------------
    def _build_samples(self, registered, unregistered, outputs) -> list[Sample]:
        samples: list[Sample] = []
        originals = {i.name: i for i in registered}
        for n, (img, spec, row, data) in enumerate(outputs):
            tampered = data != img.data
            out_fmt = SUPPORTED_FORMATS.get(row["output_format"])
            ext = out_fmt.extension if out_fmt else "bin"
            samples.append(Sample(
                sample_id=f"attack-{n:04d}", kind="attack_output", original_name=img.name, data=data,
                filename=f"suspect-{n:04d}.{ext}", tampered=tampered, decodes=decodes(data),
                category=spec["category"], operation=spec["operation"], label=spec["label"],
                replacement_of=spec["replacement"] if spec["category"] == "replace" else None,
            ))
        for img in registered:
            samples.append(Sample(f"copy-{img.name}", "unchanged_copy", img.name, img.data, img.name, False, True,
                                  label="exact copy"))
            samples.append(Sample(f"renamed-{img.name}", "unchanged_copy", img.name, bytes(img.data), "upload.bin",
                                  False, True, label="renamed copy"))
            if img.format in ("PNG", "TIFF", "BMP", "GIF"):
                reencoded = self._lossless_reencode(img)
                if reencoded is not None:
                    samples.append(Sample(f"reencode-{img.name}", "lossless_reencode", img.name, reencoded,
                                          img.name, True, True, label=f"lossless {img.format} re-save",
                                          notes=["pixel-identical, byte-different"]))
        for k, img in enumerate(unregistered):
            claimed = registered[k % len(registered)].name
            samples.append(Sample(f"unregistered-{img.name}", "unregistered", claimed, img.data, img.name,
                                  img.data != originals[claimed].data, True, label="unregistered image"))
        counts = Counter(s.kind for s in samples)
        self.say(f"Labelled samples: {dict(counts)}")
        return samples

    @staticmethod
    def _lossless_reencode(img: ds.SourceImage) -> bytes | None:
        with Image.open(io.BytesIO(img.data)) as src:
            src.load()
            pixels = src.convert("RGBA").tobytes()
            buf = io.BytesIO()
            kwargs = {"PNG": {"compress_level": 1}, "TIFF": {"compression": "raw"}}.get(img.format, {})
            src.save(buf, format=img.format, **kwargs)
        data = buf.getvalue()
        with Image.open(io.BytesIO(data)) as check:
            same_pixels = check.convert("RGBA").tobytes() == pixels
        return data if same_pixels and data != img.data else None

    # -- phase 4 ---------------------------------------------------------------------------------------------
    @staticmethod
    def _expected(sample: Sample, mode: str, sha_to_registered: dict[str, str]) -> tuple[str, bool]:
        """Expected classification and the ground-truth 'tampered' label for this mode."""
        if mode == "A_explicit":
            if sample.kind == "unregistered":
                return "MODIFIED", True  # a different, unregistered image submitted as a registered one
            if not sample.tampered:
                return "AUTHENTIC", False
            return ("MODIFIED" if sample.decodes else "INVALID_FILE"), True
        # Automatic lookup: there is no claimed identity, only the bytes.
        if not sample.decodes:
            return "INVALID_FILE", True
        if sha256_bytes(sample.data) in sha_to_registered:
            return "AUTHENTIC", False  # bytes are exactly some registered image (incl. replacement outputs)
        if sample.kind == "unregistered":
            return "UNKNOWN", True
        if mode == "B_automatic" and sample.kind == "attack_output":
            return "MODIFIED", True  # linked through the lab record
        return "UNKNOWN", True  # outside the lab / not produced by a recorded experiment

    def _verify_all(self, client, samples: list[Sample], ids: dict[str, str], mode: str) -> list[dict]:
        sha_to_registered = {}
        for s in samples:
            if s.kind == "unchanged_copy":
                sha_to_registered[sha256_bytes(s.data)] = s.original_name
        id_to_name = {v: k for k, v in ids.items()}
        rows: list[dict] = []
        for s in samples:
            form = {"reference_image_id": ids[s.original_name]} if mode == "A_explicit" and s.original_name else None
            resp, client_ms = _post_file(client, "/api/integrity/verify", s.data, s.filename, form=form)
            if resp.status_code != 201:
                raise RuntimeError(f"{mode} {s.sample_id}: HTTP {resp.status_code} {resp.text[:200]}")
            v = resp.json()
            d = v["details"]
            expected, tampered = self._expected(s, mode, sha_to_registered)
            comp = d.get("comparison") or {}
            pixels = comp.get("pixels") or {}
            similar = d.get("similar_registered_images") or []
            rows.append({
                "mode": mode, "sample_id": s.sample_id, "kind": s.kind, "category": s.category,
                "operation": s.operation, "label": s.label, "original": s.original_name or "",
                "size_bytes": len(s.data), "tampered": tampered, "decodes": s.decodes, "expected": expected,
                "actual": v["classification"], "correct": expected == v["classification"],
                "signature_status": v["signature_status"],
                "resolution": (d.get("reference") or {}).get("resolution", ""),
                "reference_name": id_to_name.get(v["reference_image_id"] or "", ""),
                "processing_ms": v["processing_time_ms"], "client_ms": round(client_ms, 3),
                "hash_ms": (d.get("timing") or {}).get("hash_ms"),
                "differing_percent": pixels.get("differing_percent"),
                "significant_percent": pixels.get("significant_percent"),
                "perceptual_distance": comp.get("perceptual_distance"),
                "metadata_changes": None if not comp.get("metadata_differences") else sum(
                    len(comp["metadata_differences"][k]) for k in ("added", "removed", "changed")),
                "similar_top1": id_to_name.get(similar[0]["image_id"], "") if similar else "",
                "similar_any": any(id_to_name.get(x["image_id"]) == s.original_name for x in similar),
                "replacement": bool(s.replacement_of),
            })
        wrong = sum(not r["correct"] for r in rows)
        self.say(f"Mode {mode}: verified {len(rows)} samples, {wrong} differ from the expected class")
        return rows

    # -- phase 5 ---------------------------------------------------------------------------------------------
    def _tamper_experiment(self, client, registered, unregistered, ids) -> list[dict]:
        db_path = self.work / "instance-a" / "data" / "eval.db"
        attacker = ReferenceSigner.load_or_create(self.work / "attacker.pem", passphrase=None, auto_generate=True)
        kinds = ["record_sha256_edited", "record_width_edited", "db_columns_rehashed_to_forgery",
                 "signature_bit_flipped", "resigned_with_attacker_key", "reference_row_deleted"]
        rows: list[dict] = []
        targets = registered[: min(self.config.tamper_subset, len(registered))]
        conn = sqlite3.connect(db_path)
        try:
            for k, img in enumerate(targets):
                kind = kinds[k % len(kinds)]
                image_id = ids[img.name]
                # A distinct, decodable forgery per target: images.sha256 is unique, so two tampered rows
                # cannot point at the same forged fingerprint.
                forgery = self._forgery(k, unregistered)
                forgery_sha = sha256_bytes(forgery)
                record, signature = conn.execute(
                    "SELECT canonical_record, digital_signature FROM trusted_references WHERE image_id=?", (image_id,)
                ).fetchone()
                payload = json.loads(record)
                submit = img.data
                if kind == "record_sha256_edited":
                    payload["sha256"] = forgery_sha
                    conn.execute("UPDATE trusted_references SET canonical_record=? WHERE image_id=?",
                                 (canonical_json(payload), image_id))
                    submit = forgery
                elif kind == "record_width_edited":
                    payload["width"] += 1
                    conn.execute("UPDATE trusted_references SET canonical_record=? WHERE image_id=?",
                                 (canonical_json(payload), image_id))
                elif kind == "db_columns_rehashed_to_forgery":
                    conn.execute("UPDATE images SET sha256=? WHERE id=?", (forgery_sha, image_id))
                    conn.execute("UPDATE trusted_references SET sha256=? WHERE image_id=?", (forgery_sha, image_id))
                    submit = forgery
                elif kind == "signature_bit_flipped":
                    raw = bytearray(base64.b64decode(signature))
                    raw[10] ^= 0x01
                    conn.execute("UPDATE trusted_references SET digital_signature=? WHERE image_id=?",
                                 (base64.b64encode(bytes(raw)).decode(), image_id))
                elif kind == "resigned_with_attacker_key":
                    payload["sha256"] = forgery_sha
                    payload["signing_key_id"] = attacker.key_id
                    signed = sign_reference(attacker, payload)
                    conn.execute("UPDATE images SET sha256=? WHERE id=?", (forgery_sha, image_id))
                    conn.execute("UPDATE trusted_references SET canonical_record=?, digital_signature=?, "
                                 "signing_key_id=?, sha256=? WHERE image_id=?",
                                 (signed.canonical_record, signed.signature.signature_b64, attacker.key_id,
                                  forgery_sha, image_id))
                    submit = forgery
                elif kind == "reference_row_deleted":
                    conn.execute("DELETE FROM trusted_references WHERE image_id=?", (image_id,))
                conn.commit()
                check = client.post(f"/api/integrity/verify-reference/{image_id}").json()
                form = {"reference_image_id": image_id}
                verdict = _post_file(client, "/api/integrity/verify", submit, "tamper-check.bin", form=form)[0].json()
                auto = _post_file(client, "/api/integrity/verify", submit, "tamper-check.bin")[0].json()
                rows.append({"image": img.name, "tamper": kind,
                             "submitted": "forgery" if submit is forgery else "original copy",
                             "reference_trusted": check["trusted"], "reasons": " | ".join(check["reasons"]),
                             "explicit_classification": verdict["classification"],
                             "automatic_classification": auto["classification"]})
        finally:
            conn.close()
        tampered_ids = {ids[t.name] for t in targets}
        controls = [client.post(f"/api/integrity/verify-reference/{ids[i.name]}").json()["trusted"]
                    for i in registered if ids[i.name] not in tampered_ids]
        rows.append({"image": "(controls)", "tamper": "none", "submitted": "",
                     "reference_trusted": f"{sum(controls)}/{len(controls)} trusted", "reasons": "",
                     "explicit_classification": "", "automatic_classification": ""})
        self.say(f"Reference tampering: {len(targets)} tampered references, {len(controls)} untampered controls")
        return rows

    def _forgery(self, k: int, unregistered: list[ds.SourceImage]) -> bytes:
        if k < len(unregistered):
            return unregistered[k].data
        return ds.generate(self.config.seed + 1000 + k, 1, 0, quick=True)[0].data

    # -- phase 6 ---------------------------------------------------------------------------------------------
    def _hash_benchmark(self) -> list[dict]:
        from app.core.hashing import sha256_file

        rows = []
        for mb in self.config.benchmark_sizes_mb:
            data = os.urandom(mb * 1024 * 1024)
            path = self.work / f"bench-{mb}.bin"
            path.write_bytes(data)
            times = []
            for _ in range(5):
                t = time.perf_counter()
                sha256_file(path)
                times.append((time.perf_counter() - t) * 1000)
            median = m.percentile(times, 50)
            rows.append({"size_mb": mb, "median_ms": round(median, 3), "mb_per_s": round(mb / (median / 1000), 1)})
        return rows

    # -- metrics ---------------------------------------------------------------------------------------------
    def _metrics(self, images, attempts, rows_a, rows_b, rows_c, tamper, registration_ms, benchmark) -> dict:
        def detection(rows, exclude_replacement=False):
            use = [r for r in rows if not (exclude_replacement and r["replacement"])]
            return m.detection_metrics((r["tampered"], r["actual"]) for r in use).as_dict()

        def accuracy(rows):
            return m.rate(sum(r["correct"] for r in rows), len(rows)).as_dict()

        attack_summary: dict[str, Any] = {}
        for cat in dict.fromkeys(a["category"] for a in attempts):
            rows = [a for a in attempts if a["category"] == cat]
            app_rows = [a for a in rows if a["applicable"]]
            na_rows = [a for a in rows if not a["applicable"]]
            executed = [a for a in app_rows if a["status"] in ("SUCCESS", "CORRUPTED_OUTPUT")]
            attack_summary[cat] = {
                "attempts": len(rows), "applicable": len(app_rows),
                "statuses": dict(Counter(a["status"] for a in rows)),
                "execution_success_rate": m.rate(len(executed), len(app_rows)).as_dict(),
                "inapplicable_refused_rate": m.rate(sum(a["status"] == "FAILED" for a in na_rows), len(na_rows)).as_dict(),
                "hash_changed_rate": m.rate(sum(bool(a["hash_changed"]) for a in executed), len(executed)).as_dict(),
                "duration_ms": m.summarize([a["duration_ms"] for a in rows if a["duration_ms"] is not None]),
            }
        applicable = [a for a in attempts if a["applicable"]]
        inapplicable = [a for a in attempts if not a["applicable"]]
        unexpected = [a for a in applicable if a["status"] == "FAILED"] + [
            a for a in inapplicable if a["status"] != "FAILED"]

        per_operation: dict[str, Any] = defaultdict(dict)
        for r in rows_a:
            if r["kind"] != "attack_output":
                continue
            key = f"{r['category']} / {r['label']}"
            per_operation[key].setdefault("rows", []).append(r)
        evidence = {}
        for key, data in per_operation.items():
            rows = data["rows"]
            def vals(field):
                return [r[field] for r in rows if r[field] is not None]
            evidence[key] = {
                "n": len(rows), "classes": dict(Counter(r["actual"] for r in rows)),
                "detected": sum(r["actual"] != "AUTHENTIC" for r in rows),
                "pixel_identical": sum(r["differing_percent"] == 0 for r in rows),
                "differing_percent_median": m.percentile(vals("differing_percent"), 50) if vals("differing_percent") else None,
                "significant_percent_median": m.percentile(vals("significant_percent"), 50) if vals("significant_percent") else None,
                "perceptual_distance_median": m.percentile(vals("perceptual_distance"), 50) if vals("perceptual_distance") else None,
            }

        def timing(rows):
            out = {"processing_ms": m.summarize([r["processing_ms"] for r in rows]),
                   "client_ms": m.summarize([r["client_ms"] for r in rows]),
                   "hash_ms": m.summarize([r["hash_ms"] for r in rows if r["hash_ms"] is not None]), "by_size": {}}
            for lo, hi, name in SIZE_BUCKETS:
                b = [r for r in rows if lo <= r["size_bytes"] < hi]
                if b:
                    out["by_size"][name] = {
                        "n": len(b), "processing_ms": m.summarize([r["processing_ms"] for r in b]),
                        "hash_ms": m.summarize([r["hash_ms"] for r in b]),
                        "mean_size_bytes": sum(r["size_bytes"] for r in b) / len(b),
                    }
            big = [r for r in rows if r["size_bytes"] >= 1_000_000 and r["hash_ms"]]
            out["in_pipeline_hash_mb_per_s"] = m.summarize([r["size_bytes"] / 1e6 / (r["hash_ms"] / 1000) for r in big])
            return out

        hint_rows = [r for r in rows_c if r["kind"] == "attack_output" and r["actual"] == "UNKNOWN"]
        hints_by_cat = {}
        for cat in dict.fromkeys(r["category"] for r in hint_rows):
            rows = [r for r in hint_rows if r["category"] == cat]
            hints_by_cat[cat] = {
                "top1_correct": m.rate(sum(r["similar_top1"] == r["original"] for r in rows), len(rows)).as_dict(),
                "listed_at_all": m.rate(sum(r["similar_any"] for r in rows), len(rows)).as_dict(),
            }
        tamper_rows = [t for t in tamper if t["tamper"] != "none"]

        return {
            "config": {"seed": self.config.seed, "registered": sum(i.role == "registered" for i in images),
                       "unregistered": sum(i.role == "unregistered" for i in images), "quick": self.config.quick,
                       "dataset": "user directory" if self.config.images_dir else "procedural (seeded)",
                       "battery_size": len(self.battery)},
            "environment": _environment(),
            "dataset": {
                "formats": dict(Counter(i.format for i in images)),
                "contents": dict(Counter(i.content for i in images)),
                "file_size_bytes": m.summarize([len(i.data) for i in images]),
                "pixels": m.summarize([i.width * i.height for i in images]),
            },
            "samples": dict(Counter(r["kind"] for r in rows_a)),
            "detection": {
                "A_explicit": detection(rows_a),
                "B_automatic_excluding_replacement": detection(rows_b, exclude_replacement=True),
                "C_outside_lab_excluding_replacement": detection(rows_c, exclude_replacement=True) if rows_c else None,
            },
            "classification_accuracy": {"A_explicit": accuracy(rows_a), "B_automatic": accuracy(rows_b),
                                        "C_outside_lab": accuracy(rows_c) if rows_c else None},
            "confusion": {"A_explicit": m.confusion((r["expected"], r["actual"]) for r in rows_a),
                          "B_automatic": m.confusion((r["expected"], r["actual"]) for r in rows_b),
                          "C_outside_lab": m.confusion((r["expected"], r["actual"]) for r in rows_c) if rows_c else None},
            "mismatches": [r for r in rows_a + rows_b + rows_c if not r["correct"]][:50],
            "replacement": {mode: dict(Counter(r["actual"] for r in rows if r["replacement"]))
                            for mode, rows in (("A_explicit", rows_a), ("B_automatic", rows_b), ("C_outside_lab", rows_c))},
            "lossless_reencode": {mode: dict(Counter(r["actual"] for r in rows if r["kind"] == "lossless_reencode"))
                                  for mode, rows in (("A_explicit", rows_a), ("B_automatic", rows_b), ("C_outside_lab", rows_c))},
            "attacks": {
                "attempts": len(attempts), "applicable": len(applicable), "inapplicable": len(inapplicable),
                "execution_success_rate": m.rate(
                    sum(a["status"] in ("SUCCESS", "CORRUPTED_OUTPUT") for a in applicable), len(applicable)).as_dict(),
                "inapplicable_refused_rate": m.rate(sum(a["status"] == "FAILED" for a in inapplicable), len(inapplicable)).as_dict(),
                "unexpected_outcomes": [{k: a[k] for k in ("image", "label", "applicable", "status", "error")} for a in unexpected],
                "by_category": attack_summary,
            },
            "evidence_by_operation": evidence,
            "perceptual_hints_outside_lab": hints_by_cat,
            "reference_tampering": {
                "detected": m.rate(sum(not t["reference_trusted"] for t in tamper_rows), len(tamper_rows)).as_dict(),
                "explicit_reference_untrusted": m.rate(
                    sum(t["explicit_classification"] == "REFERENCE_UNTRUSTED" for t in tamper_rows), len(tamper_rows)).as_dict(),
                "rows": tamper,
            },
            "timing": {
                "registration_client_ms": m.summarize(registration_ms),
                "verification_A_explicit": timing(rows_a),
                "attack_duration_ms": m.summarize([a["duration_ms"] for a in attempts if a["duration_ms"] is not None]),
                "sha256_benchmark": benchmark,
            },
            "log": self.log,
        }

    # -- output ----------------------------------------------------------------------------------------------
    def _write(self, result, attempts, verifications, tamper) -> None:
        out = self.config.out_dir
        out.mkdir(parents=True, exist_ok=True)
        for name, rows in (("attacks.csv", attempts), ("verifications.csv", verifications), ("reference_tampering.csv", tamper)):
            if not rows:
                continue
            with (out / name).open("w", newline="") as fh:
                writer = csv.DictWriter(fh, fieldnames=list(rows[0].keys()), lineterminator="\n")
                writer.writeheader()
                writer.writerows(rows)
        (out / "metrics.json").write_text(json.dumps(result, indent=2, default=str) + "\n")
        from evaluation.report import render

        (out / "report.md").write_text(render(result))
        self.say(f"Results written to {out}")
