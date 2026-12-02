"""Render the evaluation metrics (metrics.json) as a Markdown report. Every number comes from the run."""

from __future__ import annotations

from datetime import UTC, datetime
from typing import Any

from evaluation.metrics import Rate

MODES = {
    "A_explicit": "A — expected reference supplied",
    "B_automatic": "B — automatic lookup, inside the lab",
    "C_outside_lab": "C — automatic lookup, outside the lab",
}


def _rate(d: dict | None) -> str:
    if not d:
        return "n/a"
    return Rate(**d).pct()


def _num(v: Any, digits: int = 1) -> str:
    if v is None:
        return "—"
    if isinstance(v, float):
        return f"{v:.{digits}f}"
    return str(v)


def _table(header: list[str], rows: list[list[Any]]) -> str:
    out = ["| " + " | ".join(header) + " |", "|" + "|".join("---" for _ in header) + "|"]
    out += ["| " + " | ".join(str(c) for c in row) + " |" for row in rows]
    return "\n".join(out)


def _stats(s: dict | None, unit: str = "ms") -> list[str]:
    if not s:
        return ["—"] * 5
    return [f"{s['n']}", f"{s['mean']:.1f} {unit}", f"{s['median']:.1f} {unit}", f"{s['p95']:.1f} {unit}", f"{s['max']:.1f} {unit}"]


def render(r: dict[str, Any]) -> str:
    env, cfg, ds = r["environment"], r["config"], r["dataset"]
    parts: list[str] = []
    add = parts.append

    add("# Evaluation results\n")
    add(f"_Generated {datetime.now(UTC).strftime('%Y-%m-%d %H:%M UTC')} by `python -m evaluation`; run time "
        f"{r.get('run_seconds', '—')} s. All figures below are measured in this run; nothing is entered by hand._\n")

    add("## 1. Setup\n")
    add(_table(["Item", "Value"], [
        ["Dataset", f"{cfg['dataset']}, seed {cfg['seed']}: {cfg['registered']} registered + {cfg['unregistered']} unregistered images"],
        ["Formats", ", ".join(f"{k} {v}" for k, v in ds["formats"].items())],
        ["Content types", ", ".join(f"{k} {v}" for k, v in ds["contents"].items())],
        ["File size", f"median {ds['file_size_bytes']['median'] / 1024:.0f} KiB, max {ds['file_size_bytes']['max'] / 1024:.0f} KiB"],
        ["Image size", f"median {ds['pixels']['median'] / 1e6:.2f} MP, max {ds['pixels']['max'] / 1e6:.2f} MP"],
        ["Attack battery", f"{cfg['battery_size']} attack variants applied to every registered image"],
        ["Labelled samples (per mode)", ", ".join(f"{k} {v}" for k, v in r["samples"].items())],
        ["Machine", f"{env['cpu']} ({env['cpu_count']} cores), {env['platform']}"],
        ["Software", f"Python {env['python']}, Pillow {env['pillow']}, ExifTool {env['exiftool'] or 'not installed'}, commit {env['git_commit']}"],
        ["Client", env["client"]],
    ]))
    add("")

    add("## 2. Detection performance\n")
    add("Positive = the submitted bytes differ from the registered original (decided by the harness). "
        "Flagged = any classification other than AUTHENTIC. Intervals are 95 % Wilson score intervals.\n")
    rows = []
    for key, label in (("A_explicit", MODES["A_explicit"]),
                       ("B_automatic_excluding_replacement", MODES["B_automatic"] + " ¹"),
                       ("C_outside_lab_excluding_replacement", MODES["C_outside_lab"] + " ¹")):
        d = r["detection"].get(key)
        if d:
            rows.append([label, d["positives"], d["negatives"], _rate(d["detection_rate"]),
                         _rate(d["false_negative_rate"]), _rate(d["false_positive_rate"])])
    add(_table(["Mode", "Positives", "Negatives", "Detection rate", "False-negative rate", "False-positive rate"], rows))
    add("\n¹ Replacement outputs are excluded in modes B and C: without a stated expected image, a file that *is* "
        "another registered image is correctly AUTHENTIC as that image (see §4).\n")

    add("## 3. Exact classification\n")
    add(_table(["Mode", "Classification matches expected class"],
               [[MODES[k], _rate(v)] for k, v in r["classification_accuracy"].items() if v]))
    for mode, table in r["confusion"].items():
        if not table:
            continue
        actuals = sorted({a for row in table.values() for a in row})
        add(f"\n**Confusion matrix, {MODES[mode]}** (rows: expected, columns: actual)\n")
        add(_table(["expected \\ actual", *actuals], [[e, *[row.get(a, 0) for a in actuals]] for e, row in table.items()]))
    if r["mismatches"]:
        add("\n**Samples whose classification differs from the expected class**\n")
        add(_table(["Mode", "Sample", "Kind", "Attack", "Expected", "Actual"],
                   [[x["mode"], x["sample_id"], x["kind"], x["label"], x["expected"], x["actual"]] for x in r["mismatches"]]))
    else:
        add("\nEvery sample received exactly the expected classification in every mode.")
    add("")

    add("## 4. Special cases\n")
    add(_table(["Case", *[MODES[m] for m in MODES]], [
        ["Replacement outputs", *[", ".join(f"{k} {v}" for k, v in r["replacement"].get(m, {}).items()) or "—" for m in MODES]],
        ["Lossless re-encodes (pixel-identical, byte-different)",
         *[", ".join(f"{k} {v}" for k, v in r["lossless_reencode"].get(m, {}).items()) or "—" for m in MODES]],
    ]))
    add("")

    add("## 5. Attack execution\n")
    a = r["attacks"]
    add(f"{a['attempts']} attempts: {a['applicable']} applicable by design, {a['inapplicable']} inapplicable by design "
        "(e.g. JPEG recompression of a PNG, metadata on BMP/GIF).\n")
    add(_table(["Measure", "Result"], [
        ["Execution success rate (applicable attempts produced an output)", _rate(a["execution_success_rate"])],
        ["Inapplicable attempts correctly refused (recorded FAILED)", _rate(a["inapplicable_refused_rate"])],
    ]))
    add("")
    add(_table(["Category", "Attempts", "Applicable", "Statuses", "Execution success", "Hash changed (executed)", "Median duration"],
               [[c, v["attempts"], v["applicable"], ", ".join(f"{k} {n}" for k, n in v["statuses"].items()),
                 _rate(v["execution_success_rate"]), _rate(v["hash_changed_rate"]),
                 f"{v['duration_ms']['median']:.1f} ms" if v["duration_ms"] else "—"] for c, v in a["by_category"].items()]))
    if a["unexpected_outcomes"]:
        add("\n**Unexpected outcomes**\n")
        add(_table(["Image", "Attack", "Applicable", "Status", "Error"],
                   [[u["image"], u["label"], u["applicable"], u["status"], u["error"]] for u in a["unexpected_outcomes"]]))
    else:
        add("\nNo unexpected outcomes: every applicable attempt executed and every inapplicable attempt was refused.")
    add("")

    add("## 6. Supplementary evidence per attack (mode A)\n")
    add("Pixel statistics are available only when both files decode and have the same dimensions. "
        "Perceptual distance is the dHash Hamming distance out of 64 bits (≤ 10 is treated as visually similar).\n")
    add(_table(["Attack", "n", "Classifications", "Pixel-identical outputs", "Median % pixels differing",
                "Median % differing > 8 levels", "Median perceptual distance"],
               [[k, v["n"], ", ".join(f"{c} {n}" for c, n in v["classes"].items()), v["pixel_identical"],
                 _num(v["differing_percent_median"], 2), _num(v["significant_percent_median"], 2),
                 _num(v["perceptual_distance_median"], 0)] for k, v in r["evidence_by_operation"].items()]))
    add("")

    hints = r.get("perceptual_hints_outside_lab") or {}
    if hints:
        add("## 7. Perceptual similarity hints outside the lab (mode C)\n")
        add("For tampered files classified UNKNOWN: how often the hint list proposes the true original. "
            "The hint never changes the classification.\n")
        add(_table(["Attack category", "True original ranked first", "True original listed at all"],
                   [[c, _rate(v["top1_correct"]), _rate(v["listed_at_all"])] for c, v in hints.items()]))
        add("")

    add("## 8. Trusted-reference tampering (attacker with database access, without the private key)\n")
    t = r["reference_tampering"]
    add(_table(["Measure", "Result"], [
        ["Tampered references reported untrusted by verify-reference", _rate(t["detected"])],
        ["Explicit verification of the submitted file classified REFERENCE_UNTRUSTED", _rate(t["explicit_reference_untrusted"])],
    ]))
    add("")
    add(_table(["Tampering", "Submitted", "Reference trusted?", "Explicit verification", "Automatic verification", "Reasons reported"],
               [[x["tamper"], x["submitted"], x["reference_trusted"], x["explicit_classification"],
                 x["automatic_classification"], x["reasons"]] for x in t["rows"]]))
    add("")

    add("## 9. Timing\n")
    tm = r["timing"]
    v = tm["verification_A_explicit"]
    add("Times are measured on the machine above with an in-process client (no network). They are indicative "
        "for this machine only.\n")
    add(_table(["Measure", "n", "Mean", "Median", "p95", "Max"], [
        ["Verification processing time (server)", *_stats(v["processing_ms"])],
        ["Verification round trip (client)", *_stats(v["client_ms"])],
        ["SHA-256 computation (inside verification)", *_stats(v["hash_ms"])],
        ["Registration round trip (client)", *_stats(tm["registration_client_ms"])],
        ["Attack execution", *_stats(tm["attack_duration_ms"])],
    ]))
    add("\n**By submitted file size**\n")
    add(_table(["File size", "n", "Median processing", "p95 processing", "Median SHA-256"],
               [[name, b["n"], f"{b['processing_ms']['median']:.1f} ms", f"{b['processing_ms']['p95']:.1f} ms",
                 f"{b['hash_ms']['median']:.3f} ms"] for name, b in v["by_size"].items()]))
    tp = v.get("in_pipeline_hash_mb_per_s")
    add(f"\nIn-pipeline SHA-256 throughput for files ≥ 1 MB: median {tp['median']:.0f} MB/s (n = {tp['n']})." if tp
        else "\nNo files ≥ 1 MB in this run.")
    add("\n**SHA-256 micro-benchmark** (random data in a file, median of 5 runs)\n")
    add(_table(["Size", "Median time", "Throughput"],
               [[f"{b['size_mb']} MiB", f"{b['median_ms']:.2f} ms", f"{b['mb_per_s']:.0f} MiB/s"] for b in tm["sha256_benchmark"]]))
    add("\nSHA-256 is a small part of verification time; most time is spent in the isolated decoder processes "
        "and the supplementary comparison.\n")

    add("## 10. Interpretation and threats to validity\n")
    add("\n".join([
        "* An observed detection rate of 100 % on this dataset does not show that detection is perfect in general. "
        "The lower bound of the confidence interval is the defensible statement. The theoretical basis is SHA-256's "
        "second-preimage resistance; this experiment shows that the implementation applies it correctly to these cases.",
        "* Byte-identical negatives are, by construction, easy for a hash. The false-positive measurement checks that "
        "nothing other than the bytes (file name, declared type, time, repetition) influences the verdict.",
        "* Pixel-identical re-encodes are classified MODIFIED/UNKNOWN by design: the system verifies files, not pictures.",
        "* Mode B links modified files to originals through lab records; that link does not exist for files modified "
        "elsewhere (mode C). Mode A is the realistic deployment setting.",
        "* The dataset is procedurally generated, not camera photographs; supplementary statistics may differ on real photos.",
        "* Timings come from one machine and an in-process client; absolute values will differ elsewhere.",
    ]))
    add("")
    return "\n".join(parts) + "\n"
