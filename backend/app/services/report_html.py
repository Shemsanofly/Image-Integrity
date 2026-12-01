"""Printable, self-contained HTML reports (no scripts, no external resources; images embedded as data URIs).

All values are escaped with ``html.escape``; file names and metadata come from untrusted uploads.
"""

from __future__ import annotations

import html
import json
from typing import Any

CSP = "default-src 'none'; img-src data:; style-src 'unsafe-inline'; frame-ancestors 'none'"

_STYLE = """
body{font-family:system-ui,-apple-system,Segoe UI,Roboto,sans-serif;color:#0f172a;margin:2rem auto;max-width:960px;
padding:0 1rem;line-height:1.45}
h1{font-size:1.5rem;margin-bottom:.25rem}h2{font-size:1.1rem;margin-top:2rem;border-bottom:1px solid #cbd5e1;
padding-bottom:.25rem}
table{border-collapse:collapse;width:100%;font-size:.875rem;margin:.5rem 0}
th,td{border:1px solid #e2e8f0;padding:.35rem .5rem;text-align:left;vertical-align:top}
th{background:#f8fafc;width:30%;font-weight:600}
code,.mono{font-family:ui-monospace,Menlo,Consolas,monospace;font-size:.8rem;word-break:break-all}
.badge{display:inline-block;padding:.2rem .6rem;border-radius:.25rem;font-weight:700;letter-spacing:.03em}
.AUTHENTIC{background:#ccfbf1;color:#115e59}.MODIFIED{background:#fee2e2;color:#991b1b}
.UNKNOWN{background:#e2e8f0;color:#334155}.REFERENCE_UNTRUSTED{background:#fef3c7;color:#92400e}
.INVALID_FILE{background:#ede9fe;color:#5b21b6}.SUCCESS{background:#ccfbf1;color:#115e59}
.FAILED{background:#fee2e2;color:#991b1b}.CORRUPTED_OUTPUT{background:#ede9fe;color:#5b21b6}
.images{display:flex;gap:1rem;flex-wrap:wrap}.images figure{margin:0}.images img{max-width:300px;
border:1px solid #cbd5e1;background:#f1f5f9}figcaption{font-size:.75rem;color:#475569}
.notes{font-size:.8rem;color:#475569}.muted{color:#64748b;font-size:.8rem}
@media print{body{margin:0}h2{break-after:avoid}}
"""


def esc(value: Any) -> str:
    if value is None:
        return "—"
    if isinstance(value, bool):
        return "yes" if value else "no"
    if isinstance(value, (dict, list)):
        return f"<code>{html.escape(json.dumps(value, sort_keys=True, indent=1))}</code>"
    return html.escape(str(value))


def table(rows: list[tuple[str, Any]], *, raw: set[str] | None = None) -> str:
    raw = raw or set()
    cells = "".join(
        f"<tr><th>{html.escape(k)}</th><td>{v if k in raw else esc(v)}</td></tr>" for k, v in rows
    )
    return f"<table>{cells}</table>"


def mono(value: Any) -> str:
    return f'<span class="mono">{esc(value)}</span>'


def badge(value: str) -> str:
    safe = html.escape(value)
    return f'<span class="badge {safe}">{safe}</span>'


def figures(items: list[tuple[str, str | None]]) -> str:
    figs = "".join(
        f'<figure><img src="{uri}" alt="{html.escape(caption)}"><figcaption>{html.escape(caption)}</figcaption></figure>'
        for caption, uri in items
        if uri and uri.startswith("data:image/png;base64,")
    )
    return f'<div class="images">{figs}</div>' if figs else '<p class="muted">No previews available.</p>'


def page(title: str, body: str, notes: list[str], generated_at: str) -> str:
    notes_html = "".join(f"<li>{html.escape(n)}</li>" for n in notes)
    return (
        "<!doctype html><html lang=\"en\"><head><meta charset=\"utf-8\">"
        f"<title>{html.escape(title)}</title><style>{_STYLE}</style></head><body>"
        f"<h1>{html.escape(title)}</h1><p class=\"muted\">Image Integrity — generated {html.escape(generated_at)}</p>"
        f"{body}<h2>Interpretation notes</h2><ul class=\"notes\">{notes_html}</ul></body></html>"
    )


def render_verification(report: dict[str, Any], previews: dict[str, str | None]) -> str:
    v = report["verification"]
    d = v["details"]
    ref = d.get("reference") or {}
    sig = d.get("signature") or {}
    hc = d.get("hash_comparison") or {}
    comp = d.get("comparison") or {}
    pixels = comp.get("pixels") or {}
    meta = comp.get("metadata_differences") or {}
    sub = d.get("submitted") or {}

    body = [
        f"<p>{badge(v['classification'])}</p><p>{esc(v['explanation'])}</p>",
        "<h2>Submitted file</h2>",
        table([
            ("Verification ID", mono(v["id"])), ("Verified at", v["verified_at"]),
            ("File name", sub.get("filename")), ("SHA-256", mono(sub.get("sha256"))),
            ("Size (bytes)", sub.get("file_size")), ("Valid image", sub.get("valid")),
            ("Detected format", sub.get("format")),
            ("Dimensions", f"{sub.get('width')} × {sub.get('height')}" if sub.get("width") else None),
            ("Validation error", (sub.get("validation_error") or {}).get("message")),
        ], raw={"Verification ID", "SHA-256"}),
        "<h2>Trusted reference</h2>",
        table([
            ("Reference image ID", mono(ref.get("image_id"))), ("Original file name", ref.get("original_filename")),
            ("How it was identified", ref.get("resolution")), ("Signature status", v["signature_status"]),
            ("Signing key", mono(sig.get("signing_key_id"))), ("Problems found", sig.get("reasons") or None),
            ("Stored original intact", sig.get("stored_original_intact")),
        ], raw={"Reference image ID", "Signing key"}) if ref else "<p>No trusted reference was associated.</p>",
        "<h2>Fingerprint comparison</h2>",
        table([
            ("Submitted SHA-256", mono(hc.get("submitted_sha256"))),
            ("Signed reference SHA-256", mono(hc.get("signed_reference_sha256"))),
            ("Match", hc.get("match")),
        ], raw={"Submitted SHA-256", "Signed reference SHA-256"}) if hc else "<p>Not applicable.</p>",
        "<h2>Supplementary evidence</h2>",
        figures([
            ("Registered original", previews.get("reference")),
            ("Submitted file", previews.get("submission")),
            ("Differences (red)", previews.get("difference")),
        ]),
    ]
    if comp.get("available"):
        body.append(table([
            ("Same format", comp.get("same_format")), ("Same dimensions", comp.get("same_dimensions")),
            ("Size difference (bytes)", comp.get("size_difference_bytes")),
            ("Perceptual distance (of 64)", comp.get("perceptual_distance")),
            ("Differing pixels", f"{pixels.get('differing_pixels')} ({pixels.get('differing_percent')} %)"
             if pixels.get("available") else pixels.get("reason")),
            ("Significant differences (> 8 levels)", f"{pixels.get('significant_pixels')} "
             f"({pixels.get('significant_percent')} %)" if pixels.get("available") else None),
            ("Metadata added", meta.get("added") or None), ("Metadata removed", meta.get("removed") or None),
            ("Metadata changed", meta.get("changed") or None),
        ]))
    else:
        body.append(f"<p class=\"muted\">{esc(comp.get('reason'))}</p>")
    if d.get("matches_other_registered_image"):
        other = d["matches_other_registered_image"]
        body.append(f"<p><strong>Note:</strong> the submitted bytes are exactly registered image "
                    f"{mono(other.get('image_id'))} ({esc(other.get('original_filename'))}).</p>")
    if report.get("related_experiments"):
        body.append("<h2>Produced by lab experiments</h2>")
        body.append(table([(e["id"], f"{e['attack_type']}/{e['operation']} — {e['execution_status']}")
                           for e in report["related_experiments"]]))
    notes = list(dict.fromkeys(list(d.get("notes") or []) + report["notes"]))
    return page("Integrity verification report", "".join(body), notes, report["generated_at"])


def render_experiment(report: dict[str, Any], previews: dict[str, str | None]) -> str:
    e = report["experiment"]
    out = e.get("output") or {}
    original = report.get("original_image") or {}
    body = [
        f"<p>{badge(e['execution_status'])}</p>",
        "<h2>Experiment</h2>",
        table([
            ("Experiment ID", mono(e["id"])), ("Executed at", e["created_at"]),
            ("Attack category", e["attack_type"]), ("Operation", e["operation"]),
            ("Parameters", e["parameters"]), ("Error", e.get("error_message")),
        ], raw={"Experiment ID"}),
        "<h2>Fingerprints</h2>",
        table([
            ("Original image", f"{mono(original.get('id'))} {esc(original.get('original_filename'))}"),
            ("Original SHA-256", mono(e["original_sha256"])), ("Modified SHA-256", mono(e.get("modified_sha256"))),
            ("Hash changed", e.get("hash_changed")),
            ("Replacement image", mono(e.get("replacement_image_id"))),
        ], raw={"Original image", "Original SHA-256", "Modified SHA-256", "Replacement image"}),
        "<h2>Output</h2>",
        table([
            ("Version ID", mono(out.get("version_id"))), ("Format", out.get("image_format")),
            ("Decodable", out.get("is_decodable")), ("Size (bytes)", out.get("file_size")),
        ], raw={"Version ID"}) if out else "<p>No output file was produced.</p>",
        figures([("Registered original", previews.get("original")), ("Attack output", previews.get("output"))]),
        "<h2>Result details</h2>", table(sorted((k, v) for k, v in (e.get("result_details") or {}).items())),
    ]
    verifs = report.get("verifications_of_output") or []
    body.append("<h2>Verifications of this output</h2>")
    body.append(
        table([(v["id"], f"{v['classification']} ({v['verified_at']})") for v in verifs])
        if verifs else "<p class=\"muted\">This output has not been submitted for verification yet.</p>"
    )
    return page("Attack experiment report", "".join(body), report["notes"], report["generated_at"])
