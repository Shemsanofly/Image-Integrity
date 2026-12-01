# Milestone 4 — Integration: Delivery Report

**Date:** 2026-12-01
**Scope (from the plan):** connect the frontend to the backend, integrate attack simulation with
verification, implement comparison and reporting. Exit criterion: the acceptance demonstration of §17 works
through the UI.

## 1. What was implemented

### Backend

* **Reports API** (`api/reports.py`, `services/reports.py`, `services/report_html.py`), as in §10:
  * `GET /api/reports/summary`: totals, verification counts per classification, signature statuses,
    experiment statuses, per-category attack statistics (all six categories, including zero counts) and
    recent audit activity.
  * `GET /api/reports/experiments/{id}`: experiment, original/replacement image, and **every verification of
    this experiment's output** (linked by SHA-256).
  * `GET /api/reports/verification/{id}`: verification with full evidence, reference image, and the lab
    experiments that produced the submitted bytes.
  * Both report endpoints support `format=json|html` and `download=true`. HTML reports are self-contained and
    printable, with embedded thumbnails (reference, submission, difference image), escaped values and a
    strict CSP (D29).
  * `GET /api/reports/export/experiments.csv` and `…/verifications.csv`, with protection against spreadsheet
    formula injection (D30).
* **`GET /api/system/info`**: read-only limits, formats, key ID and schema version; no secrets or paths (D33).
* Refactor: the response presenters (`experiment_out`, `verification_out`) moved into the schema modules,
  so services no longer import from the API layer.

### Frontend (all pages from §11)

| Page | Implemented |
|---|---|
| Dashboard | Totals; verification results for each of the five classifications; attack-category statistics as a stacked bar chart (Recharts) with legend, hover tooltip and a table view; recent activity with links |
| Image registration | (M1) plus a link straight into the lab |
| Registered images / detail | (M1–M2) plus "Open in offensive lab", "Verify a file against this image" and **"Check reference signature"** (shows reasons when untrusted) |
| Offensive laboratory | Image selector with preview; category tabs; operation selector with description; **parameter form generated from each operation's JSON Schema** (numbers with bounds, choices, booleans, colour pickers, date-times, image picker for replacement, JSON for pixel lists); server validation errors mapped to fields; result with before/after hashes, side-by-side previews, parameters and result details; experiment history |
| Experiment detail | Full experiment record, report link, "Verify this output" |
| Defensive verification | Upload any file, or **load an experiment's output directly from the lab**; optional expected reference; recent verifications |
| Verification result | Classification banner with explanation and signature status; fingerprint comparison; trusted-reference panel (how it was found, key, problems, stored-original state, linked experiments); submitted-file facts and timing; **reference / submission / difference previews**; pixel statistics; metadata-difference table; replacement warning; perceptually similar images with "Verify against this image"; notes; printable report and JSON |
| Reports | Integrity statistics; verification and experiment histories with filters and paging; HTML report per record; CSV export |
| Settings | API token (per browser), server configuration, public signing key with copy, and the nine technical limitations from §8 |

Design notes:

* Classification and status badges always combine an icon, a text label and colour, so they don't rely on
  colour alone.
* The chart follows the project's data-visualisation rules. Its palette was validated with the bundled
  validator: blue/orange/aqua pass every check, with adjacent CVD ΔE ≥ 12.6. The two lighter colours are
  below 3:1 contrast on white, so a table view is provided as required. The legend is in stack order with
  labels in text colour, there is a 2 px gap between segments, and the tooltip shows a swatch per row with
  the counts.
* No animations (as the brief asks). Pages are lazy-loaded, so the charting library loads only with the
  dashboard; the main bundle is 89.5 kB gzipped.
* The layout works at phone width (390 px), with no horizontal page scroll (checked in a browser).

### Acceptance test in a real browser (`frontend/e2e/acceptance.spec.ts`)

Playwright drives the complete §17 demonstration through the UI against isolated servers and a throwaway
data directory (`./scripts/run_e2e.sh`): register → hash and signature shown → open the lab → pixel attack
(SUCCESS, hash changed, output preview, history row) → "Verify this output" → **MODIFIED** with valid
signature, "Different", "identified as lab experiment output" and a difference image → the original's bytes
are unchanged (checked against the fixture's SHA-256) → unchanged copy **AUTHENTIC** (with the
not-a-safety-claim note) → unregistered **UNKNOWN** → reference tampered in the database without the key →
"Check reference signature" reports **not trusted** with "signature does not match", and re-verifying the
original gives **REFERENCE_UNTRUSTED** → dashboard counts match.

## 2. Files

Created:

```
backend/app/api/reports.py
backend/app/services/{reports,report_html}.py
backend/tests/test_reports_api.py
frontend/src/components/{badges,ImageSelect,ParamForm,ExperimentResult,ExperimentTable,VerificationResult,AttackCategoryChart}.tsx
frontend/src/pages/{DashboardPage,LabPage,ExperimentPage,VerifyPage,VerificationPage,ReportsPage,SettingsPage}.tsx
frontend/src/lib/schemaForm.ts  frontend/src/lib/schemaForm.test.ts
frontend/playwright.config.ts  frontend/e2e/acceptance.spec.ts  frontend/e2e/fixtures/{original.jpg,unregistered.png}
scripts/run_e2e.sh
docs/milestones/milestone-4.md
```

Modified:

```
backend/app/api/{attacks,integrity,system}.py  backend/app/schemas/{attack,integrity,image}.py  backend/app/main.py
frontend/src/{App.tsx,services/api.ts,types/api.ts,components/ui.tsx,components/Layout.tsx}
frontend/src/pages/{RegisterPage,ImageDetailPage}.tsx
frontend/{package.json,package-lock.json,tsconfig.node.json,vite.config.ts}
README.md  .gitignore  docs/IMPLEMENTATION_PLAN.md (D28–D34)
```

New dependencies: `recharts@3.11.3` and `@playwright/test@1.63.0` (dev).

## 3. Test results (actual output)

| Suite | Result |
|---|---|
| Backend pytest (`./scripts/test.sh`) | **209 passed** (9 new in `test_reports_api.py`: summary counts incl. empty DB, experiment↔verification linking both ways, self-contained and escaped HTML with exactly the expected embedded previews and CSP, 404/422 handling, CSV content, **CSV formula neutralisation**, system info without secrets or paths) |
| Frontend type-check (app + node configs) | clean |
| Frontend vitest | **18 passed** (8 new: schema→form mapping against the real backend schemas, defaults, payload building, range/integer/JSON/pattern validation, colour conversion) |
| Frontend production build | OK, no warnings |
| **UI acceptance test** (`./scripts/run_e2e.sh`, Chromium) | **1 passed**, covering acceptance criteria 1–14 |

**Checking the UI test can fail:** with the backend's signature check disabled, the UI test failed exactly
at criterion 14 ("signature does not match" missing). Notably, the consistency check still marked the
reference untrusted, which shows the defence in depth. The test passed again after the code was restored.

**Visual review:** I screenshotted every page with seeded data at 1400 px and 390 px. Two problems were
found and fixed:

1. The chart legend used series colours for its text and was out of stack order; the tooltip had the same
   problems. Both were replaced with text-coloured, stack-ordered versions.
2. Chart animation made the bars invisible in early screenshots. Animation is now off, as the brief asks.

Also fixed: a duplicated "UTC" hint, chart label width on phones, and a bundle-size warning (lazy-loaded
pages). No browser console errors, and the HTML report loaded with no blocked requests.

## 4. Outstanding issues and limitations

1. **The UI test needs a Playwright browser.** On a new machine run
   `cd frontend && npx playwright install chromium` once. `scripts/test.sh` does not include it, so the
   default test run needs no browser.
2. **The dashboard chart is light-mode only.** The app has no dark theme; the chart palette was validated
   for light mode only.
3. **Reports are generated on demand** and not archived in `storage/reports/` (D28). Saving a report means
   downloading it.
4. **Dashboard activity** shows the latest 15 audit events; there is no full audit-log browser in the UI
   (the data is in `audit_logs`).
5. **The per-browser API token** is kept in `localStorage`, which is adequate for a lab. A multi-user
   deployment would need real user authentication (not in scope).
6. **Image list thumbnails** load full originals (unchanged from M1).
7. The third-party Starlette/httpx test-client deprecation warning remains.

## 5. How to run

```bash
./scripts/setup.sh
```

```bash
./scripts/run_backend.sh
```

```bash
./scripts/run_frontend.sh
```

Open http://127.0.0.1:5173. To run the tests:

```bash
./scripts/test.sh
```

```bash
./scripts/run_e2e.sh
```
