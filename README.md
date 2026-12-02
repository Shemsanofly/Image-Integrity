# Image Integrity: An Offensive and Defensive Security System

A web application that lets an organisation **establish a trusted reference** for a digital image,
**simulate unauthorised modifications** in a controlled lab, and **detect and report changes** when the image
is submitted again.

> **What this is not.** This is not an antivirus, malware scanner or image-exploit tool. "Authentic" means
> only that a file's bytes are identical to the bytes that were registered and that the registration record is
> signed by the system's key. It does not mean the image is safe, or that its content is truthful.

## Project status

| Milestone | Status |
|---|---|
| 1. Foundation: storage, SHA-256, validation, signed registration, frontend scaffold | **Done** ([report](docs/milestones/milestone-1.md)) |
| 2. Offensive engine (pixel, geometric, replacement, metadata, compression, binary attacks) | **Done** ([report](docs/milestones/milestone-2.md), [catalogue](docs/OFFENSIVE_ENGINE.md)) |
| 3. Defensive engine (verification, classification, evidence) | **Done** ([report](docs/milestones/milestone-3.md), [details](docs/DEFENSIVE_ENGINE.md)) |
| 4. Integration (lab UI, verification UI, comparison, reports, dashboard) | **Done** ([report](docs/milestones/milestone-4.md)) |
| 5. Evaluation (labelled dataset, metrics) | **Done** ([report](docs/milestones/milestone-5.md), [method & results](docs/EVALUATION.md)) |
| 6. Academic documentation | **Done** ([report](docs/report/README.md), [demo](docs/DEMO.md), [defence](docs/defense/README.md), [milestone report](docs/milestones/milestone-6.md)) |

All milestones are complete. The academic report is in [docs/report/](docs/report/README.md); a Word build is
at `docs/report/build/Image-Integrity-Report.docx`. To run a live demonstration on fresh, separate data:

```bash
./scripts/run_demo.sh
```

Then follow [docs/DEMO.md](docs/DEMO.md).

## Requirements

* Python **3.12+**
* Node.js **20+** and npm
* Optional: [ExifTool](https://exiftool.org/) for metadata attacks on WebP and TIFF (JPEG and PNG need
  nothing extra). `GET /api/health` reports whether it was found.
* Linux or macOS recommended. On Windows the app runs, but the decoder's memory/CPU limits (`resource`
  module) are unavailable; the timeout and pixel limit still apply.

## Quick start

```bash
./scripts/setup.sh
```

In one terminal, start the API (http://127.0.0.1:8000, interactive docs at http://127.0.0.1:8000/docs):

```bash
./scripts/run_backend.sh
```

In a second terminal, start the frontend (http://127.0.0.1:5173):

```bash
./scripts/run_frontend.sh
```

On first start the backend creates `backend/storage/`, `backend/data/image_integrity.db` and an Ed25519 signing
key in `backend/keys/`. **Back up the key**: references signed by it cannot be verified without it. See
[docs/KEY_MANAGEMENT.md](docs/KEY_MANAGEMENT.md).

### Manual commands (without the scripts)

```bash
cd backend && python3.12 -m venv .venv && .venv/bin/pip install -r requirements-dev.txt
```

```bash
cd backend && .venv/bin/uvicorn app.main:create_app --factory --host 127.0.0.1 --port 8000
```

```bash
cd frontend && npm ci && npm run dev
```

### Using the application: attacker and defender workspaces

The start page lets you choose a workspace. The attacker and the defender work in **separate workspaces**,
and with role tokens configured the server enforces the separation (see
[docs/ROLE_SEPARATION.md](docs/ROLE_SEPARATION.md)).

| Workspace | Pages | Purpose |
|---|---|---|
| **Attacker** (red team) `/attacker` | Dashboard, Targets, Attack lab, My experiments | Pick a registered target, run controlled tampering on a copy, download the tampered file to hand over |
| **Defender** (blue team) `/defender` | Dashboard, Register image, Trusted references, Verify image, Verification reports | Register references, verify received files (optionally naming the expected image), check reference signatures, print or export reports |
| **Instructor overview** (admin) `/overview` | Overview dashboard, All reports | Both sides' statistics, histories and CSV exports |
| Shared | Settings | Role token for this browser, server configuration, public key, technical limitations |

Without tokens the server runs in **local-lab mode**: everything is reachable and the interface shows a banner
saying the roles are not enforced. To enforce them, set `IIS_ATTACKER_TOKEN`, `IIS_DEFENDER_TOKEN` and
`IIS_API_TOKEN` (see `.env.example`).

### Tests

Run everything (backend pytest, frontend type-check, frontend unit tests, production build):

```bash
./scripts/test.sh
```

Run the browser acceptance test of the complete demonstration (§17). It starts its own isolated servers. The
first time on a new machine, install the browser with `cd frontend && npx playwright install chromium`.

```bash
./scripts/run_e2e.sh
```

Run the backend test suite in an isolated Docker container (unprivileged user, read-only filesystem,
no network):

```bash
./scripts/docker_test.sh
```

### Evaluation

Reproduce the controlled evaluation (labelled dataset, detection/false-positive/false-negative rates,
attack success rate, timings). It takes several minutes; results go to `docs/evaluation/results/`.
See [docs/EVALUATION.md](docs/EVALUATION.md).

```bash
cd backend && .venv/bin/python -m evaluation --out ../docs/evaluation/results
```

Or run the backend tests on their own:

```bash
cd backend && .venv/bin/python -m pytest -v
```

## Configuration

All settings are environment variables prefixed `IIS_` (or `backend/.env`). See [.env.example](.env.example).
Important ones:

| Variable | Default | Purpose |
|---|---|---|
| `IIS_ATTACKER_TOKEN`, `IIS_DEFENDER_TOKEN`, `IIS_API_TOKEN` | unset | Role tokens (attacker, defender, admin). If any is set, every role-specific endpoint requires `Authorization: Bearer <token>` and the token decides the role. **Set them whenever the API is reachable by anyone but you.** |
| `IIS_SIGNING_KEY_PASSPHRASE` | unset | Encrypts the private signing key at rest |
| `IIS_AUTO_GENERATE_SIGNING_KEY` | `true` | Set `false` in production so a missing key is an error |
| `IIS_MAX_UPLOAD_BYTES` | 20 MiB | Upload size limit |
| `IIS_MAX_IMAGE_PIXELS` | 50,000,000 | Decompression-bomb limit; also caps attack output dimensions |
| `IIS_MAX_ATTACK_OUTPUT_BYTES` | 100 MiB | Largest file an attack may produce |

If role tokens are set, enter the appropriate token on the frontend's Settings page; it is stored only in that
browser.

## API

| Method | Path | Description |
|---|---|---|
| `GET` | `/api/health` | Status, signing key ID, auth mode, ExifTool availability |
| `GET` | `/api/auth/whoami` | Role of the supplied token and the workspaces it may use |
| `GET` | `/api/keys/public` | Ed25519 public key (PEM) for independent signature verification |
| `POST` | `/api/images/register` | Register an image (multipart field `file`); returns image + signed reference |
| `GET` | `/api/images` | List registered images (`limit`, `offset`) |
| `GET` | `/api/images/{id}` | Image details and its trusted reference |
| `GET` | `/api/images/{id}/versions` | Modified versions produced by offensive experiments |
| `GET` | `/api/images/{id}/content` | The registered original's bytes (served via the API, never from a public folder) |
| `GET` | `/api/attacks` | Attack catalogue with parameter JSON Schemas |
| `POST` | `/api/attacks/{pixel,transform,replace,metadata,compression,binary}` | Run an attack on a copy: `{"image_id", "operation", "parameters"}` |
| `GET` | `/api/attacks/experiments` | List experiments (`image_id`, `attack_type`, `execution_status`, `limit`, `offset`) |
| `GET` | `/api/attacks/experiments/{id}` | One experiment record |
| `GET` | `/api/attacks/experiments/{id}/output` | The produced file (undecodable outputs served as a download, never rendered) |
| `POST` | `/api/integrity/verify` | Verify an image (multipart `file`, optional `reference_image_id`, `use_lab_records`) → AUTHENTIC / MODIFIED / UNKNOWN / REFERENCE_UNTRUSTED / INVALID_FILE with evidence |
| `GET` | `/api/integrity/records` | List verification records (`classification`, `reference_image_id`, `limit`, `offset`) |
| `GET` | `/api/integrity/records/{id}` | One verification record with full evidence |
| `GET` | `/api/integrity/records/{id}/submission` | The submitted file as received (invalid files only as a download) |
| `GET` | `/api/integrity/records/{id}/difference` | Difference image (PNG), when available |
| `POST` | `/api/integrity/verify-reference/{image_id}` | Check a trusted reference's signature and consistency |
| `GET` | `/api/reports/summary` | Dashboard statistics and recent activity (each role sees its own side; `scope` narrows) |
| `GET` | `/api/reports/experiments/{id}` | Experiment report (`format=json\|html`, `download=true`) incl. verifications of its output |
| `GET` | `/api/reports/verification/{id}` | Verification report with evidence (`format=json\|html`, `download=true`) |
| `GET` | `/api/reports/export/{experiments,verifications}.csv` | Full history export |
| `GET` | `/api/system/info` | Read-only configuration (limits, formats, key ID, schema version) |

Errors use one envelope: `{"error": {"code": "...", "message": "...", "details": {...}}}`.
Status codes used: 201, 401, 404, 409 (duplicate), 413 (too large), 415 (unsupported format), 422 (invalid image
or request), 500 (generic, no internal details).

## Repository layout

```
backend/
  app/
    api/         HTTP routes and dependencies
    core/        config, hashing, storage, upload validation, isolated decode worker, middleware
    database/    SQLAlchemy engine/session
    defensive/   signing, canonical records, reference verification, classification, comparison
    offensive/   attack operations (pure functions over in-memory bytes) and container editing
    models/      ORM models (complete schema)
    schemas/     Pydantic API schemas
    services/    use cases (registration, attacks, verification, reports, audit)
    main.py      application factory
  tests/         pytest suite
frontend/
  src/ components/ pages/ services/ hooks/ types/ lib/
  e2e/           Playwright acceptance test and its fixture images
backend/evaluation/  evaluation harness (dataset, attack battery, metrics, report)
docker/          test-runner image
docs/            implementation plan, engine docs, evaluation, milestone reports
  report/        academic report (chapters, diagrams, figures, Word build)
  defense/       slides and anticipated questions
scripts/         setup, run and test helpers
```

### Upgrading a development database

The schema has a version number. Milestone 2 databases (version 2) are upgraded automatically, without data
loss. If the backend refuses to start with "Database schema version … cannot be migrated automatically",
the database comes from Milestone 1. Back it up if needed, then run:

```bash
./scripts/reset_dev_data.sh
```

This removes the database and stored images and keeps the signing key.
