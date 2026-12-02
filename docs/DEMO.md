# Demonstration Script

A repeatable, roughly 12-minute live demonstration of the complete workflow (acceptance criteria 1–14 of
the brief). The same flow is automated in `frontend/e2e/acceptance.spec.ts`, which is also the fallback if
the live demo fails.

## Before the session

| Check | Command or action |
|---|---|
| Dependencies installed | `./scripts/setup.sh` (once) |
| All tests pass | `./scripts/test.sh` |
| Browser test passes | `./scripts/run_e2e.sh` |
| Fallback material ready | screenshots in `docs/report/figures/`, a generated report in `docs/evaluation/results/report.md` |
| Start the demo | `./scripts/run_demo.sh`, then open http://127.0.0.1:5173 |

`run_demo.sh` uses its own `demo-data/` directory and wipes it on each start (`--keep` reuses it), so the
dashboard starts empty and no real data is touched.

Sample files: `frontend/e2e/fixtures/original.jpg` (to register) and `frontend/e2e/fixtures/unregistered.png`
(never registered).

## Script

| Time | Step | Say / show | Expected result | Criterion |
|---|---|---|---|---|
| 0:00 | Dashboard | "Integrity here means byte-for-byte identity with a signed reference — not malware scanning, not truthfulness." | Empty counters | — |
| 0:45 | **Register Image** → choose `original.jpg` → *Register as trusted reference* | The browser computes its own SHA-256 before upload | "Trusted reference created and signed"; local and server hashes identical; signed canonical record visible | 1, 2 |
| 2:00 | *Open in offensive lab* → **Pixel manipulation** → *Add rectangle* (x 60, y 60, w 50, h 40) → *Run attack on a copy* | "The original is never touched; the attack works on an in-memory copy" | Status Success; "Changed: the output is a different file"; before/after previews; history row | 3–6 |
| 3:30 | *Verify this output* → *Verify integrity* | "The lab output is submitted like any other upload" | **MODIFIED**, valid signature, hashes "Different", difference image highlights the rectangle | 7–10 |
| 5:00 | Lab → **Metadata manipulation** → *Change metadata fields*, Artist "Someone Else" → run → *Verify this output* | "Pixels are identical; only the Artist field changed" | **MODIFIED**; 0 % pixels differ; metadata table shows EXIF:Artist changed | (limitation L4) |
| 6:30 | **Verify Image** → upload `original.jpg` | "An unchanged copy" | **AUTHENTIC**, with the note that this does not mean safe | 12 |
| 7:15 | **Verify Image** → upload `unregistered.png` | "Never registered — the system must not call it modified" | **UNKNOWN**, signature "not checked" | 13 |
| 8:00 | Registered Images → the image → **Check reference signature** | "The reference is trusted" | Trusted | — |
| 8:30 | Simulate an attacker with database access but no key (command below) → *Check reference signature* again | "The attacker changed one value in the signed record" | **Reference NOT trusted**: signature mismatch, column mismatch | 14 |
| 9:15 | Verify `original.jpg` again | "Even the genuine file can't be confirmed against a broken reference" | **REFERENCE_UNTRUSTED** | 14 |
| 10:00 | Registered image page → Modified versions | "The original is unchanged" | Stored SHA-256 still equal to the registration value | 11 |
| 10:30 | **Reports** → *HTML* report for the MODIFIED result; *Export CSV* | Printable, self-contained evidence | Report opens; CSV downloads | — |
| 11:15 | **Dashboard** | Counters per classification; attack statistics chart (table view) | — | — |
| 11:45 | Close | Point to the evaluation results (618/618 detected, 0/48 false positives, with intervals) and the limitations | — | — |

### Simulating the attacker (step at 8:30)

Run in a second terminal from the repository root. It changes the width inside one signed record in the
demo database, exactly as an attacker with write access to the database could:

```bash
backend/.venv/bin/python -c "import sqlite3; c=sqlite3.connect('demo-data/data/demo.db'); n=c.execute(\"UPDATE trusted_references SET canonical_record=replace(canonical_record,'\\\"width\\\":480','\\\"width\\\":481')\").rowcount; c.commit(); print('records altered:', n)"
```

It should print `records altered: 1`.

## If something goes wrong

| Problem | Recovery |
|---|---|
| Port already in use | Stop other servers (`./scripts/run_backend.sh` or `run_frontend.sh` sessions) and restart `run_demo.sh` |
| Upload rejected | Check the file is one of the fixtures; any rejection message is part of the demo (e.g. an SVG shows `unsupported_format`) |
| Demo state is confusing | `Ctrl+C`, then `./scripts/run_demo.sh` to start fresh (about 10 s) |
| Live demo fails completely | Run `./scripts/run_e2e.sh` (same flow, automated, about 10 s) and walk through `docs/report/figures/` |

## Questions to expect

See [defense/questions-and-answers.md](defense/questions-and-answers.md).
