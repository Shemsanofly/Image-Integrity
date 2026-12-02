# Technical Implementation Plan

**Project:** Image Integrity: An Offensive and Defensive Security System
**Status of this document:** living plan; each milestone section is updated when that milestone is delivered.

---

## 1. Development environment (inspected at project start, 2026-12-01)

| Item | Found | Decision |
|---|---|---|
| OS / arch | Linux x86_64, 4 CPU, 15 GiB RAM | Ordinary dev machine is sufficient |
| Python | 3.12 (`/usr/bin/python3.12`) and 3.13 | Backend targets **Python 3.12+**; venv built with 3.12 to prove the minimum version works |
| Node / npm | Node 22, npm 10 | Vite + React + TypeScript frontend |
| Docker | Docker CLI 29 present | Optional isolated test runner (added in Milestone 5) |
| ExifTool | **not installed** | Optional; metadata attacks use Pillow first and detect ExifTool at runtime (Milestone 2) |
| Repository | Empty, branch `claude/inspiring-clarke-qyf0lx` | Project created from scratch |

## 2. Scope statement

The system establishes a **trusted reference** for an image (SHA-256 fingerprint + Ed25519-signed canonical
record), lets an authorised user **simulate tampering** on *copies* of that image, and **verifies**
submitted images against the trusted references.

It is **not** an antivirus, malware scanner, steganography detector or image-exploit tool. "AUTHENTIC" means
only "these bytes are identical to the bytes that were registered, and the registration record is
signed by our key". It says nothing about whether the content is safe or truthful.

## 3. Architecture

```
┌──────────────────────────┐        REST/JSON + multipart        ┌─────────────────────────────────────────┐
│ Frontend (React/TS/Vite) │  ─────────────────────────────────► │ FastAPI application (backend/app)       │
│  pages/ components/      │                                      │  api/        HTTP layer only           │
│  services/api.ts         │ ◄─────────────────────────────────── │  services/   use-case orchestration    │
└──────────────────────────┘                                      │  core/       config, hashing, storage, │
                                                                  │              upload validation, errors │
                                                                  │  defensive/  signing, canonical records│
                                                                  │              verification (M3)         │
                                                                  │  offensive/  attack engine (M2)        │
                                                                  │  models/     SQLAlchemy ORM            │
                                                                  │  schemas/    Pydantic API contracts    │
                                                                  └──────┬──────────────┬─────────┬────────┘
                                                                         │              │         │
                                                             SQLite (data/)   storage/ (files)  keys/ (Ed25519)
                                                                                    │
                                                              isolated decode worker (subprocess, rlimits)
```

Separation rules:

* `api/` never touches the filesystem or crypto directly; it calls `services/`.
* `offensive/` may **read** originals and **write only** into `storage/versions/`. It never writes to
  `storage/originals/` and never touches `trusted_references`.
* `defensive/` owns the signing key and every decision about trust. The private key never leaves this module
  and is never serialised into an API response.
* Shared, side-effect-free primitives (hashing, format sniffing, storage path rules) live in `core/`.

### 3.1 Storage layout (outside any public web directory)

```
backend/
├── data/image_integrity.db        SQLite database (metadata only, never image bytes)
├── keys/reference_signing_key.pem Ed25519 private key, 0600, optionally passphrase-encrypted
├── keys/reference_signing_key.pub Public key (PEM), also served at GET /api/keys/public
└── storage/
    ├── originals/    registered originals, random names, made read-only (0444) after write
    ├── versions/     attack outputs (M2)
    ├── submissions/  files submitted for verification (M3)
    ├── reports/      exported reports (M4/M5)
    └── tmp/          in-flight uploads, removed after processing
```

All three locations are configurable via environment variables (`.env.example`).

## 4. Key technical decisions

| # | Decision | Rationale |
|---|---|---|
| D1 | **UUID4** string primary keys for images, references, versions, experiments, verifications | Unguessable, no enumeration of records; audit log uses an integer key since it is append-only |
| D2 | Stored filenames are `secrets.token_hex(16)` + extension derived from the **detected** format | Never use client-supplied names on disk; eliminates path traversal and collisions |
| D3 | DB stores paths **relative** to the storage root; every resolution is checked to stay inside the root | Storage can move; DB contents never leak absolute paths; defence in depth against traversal |
| D4 | Files are written with exclusive-create (`open(..., "xb")`) and originals are `chmod 0444` | Satisfies "never overwrite the registered original" at the filesystem level, not only in code paths |
| D5 | Format detection = **magic bytes** allow-list (JPEG, PNG, GIF, WebP, BMP, TIFF) **and** Pillow decode restricted to that same allow-list, and both must agree | Extension is ignored for trust; Pillow is never allowed to dispatch to risky plugins (e.g. EPS → Ghostscript). SVG is rejected outright (no magic, active content) |
| D6 | Decoding of untrusted images runs in a **separate short-lived Python process** with `RLIMIT_AS`, `RLIMIT_CPU`, a wall-clock timeout, and Pillow's decompression-bomb limit raised to an error | A malformed file can crash or exhaust only the worker, not the API process. On platforms without `resource` (Windows) the timeout and pixel limit still apply; documented |
| D7 | Upload size enforced twice: ASGI middleware rejects oversized bodies early (Content-Length and streamed count), and the service enforces the per-file limit while streaming | Prevents large bodies from being fully spooled before rejection |
| D8 | SHA-256 computed **while streaming** the upload to disk, then recomputed from the stored file before commit | Single pass for performance; recomputation proves the stored bytes are the hashed bytes |
| D9 | Trusted reference = **canonical JSON** (sorted keys, no whitespace, ASCII) signed with **Ed25519**; the exact signed string is stored | Deterministic bytes to sign/verify; storing the exact string avoids re-serialisation ambiguity |
| D10 | Verification (M3) trusts the `sha256` **inside the signed canonical record**, and additionally checks that the plain DB columns agree with it | An attacker who edits `images.sha256` without the key is detected, not trusted |
| D11 | Signing key auto-generated on first start in development (configurable off); written `0600`; optional passphrase via env var | Works out of the box locally while documenting production key protection |
| D12 | Duplicate registration of identical bytes returns **409** with the existing image ID | One trusted reference per fingerprint keeps hash lookup unambiguous |
| D13 | Schema created with `metadata.create_all` (no Alembic) | Single-user lab app; fewer moving parts. If the schema changes between milestones the dev DB must be recreated; noted in each milestone report |
| D14 | Optional bearer token (`IIS_API_TOKEN`) protects mutating endpoints; when unset the server is "local lab mode" and binds to 127.0.0.1 by default | Meets "authentication if deployed beyond a local lab" without burdening local use |

### 4.1 Decisions added in Milestone 2

| # | Decision | Rationale |
|---|---|---|
| D15 | Schema version stored in SQLite `PRAGMA user_version`; startup refuses an older database and points to `scripts/reset_dev_data.sh` | Keeps D13 (no migration tool) safe: a schema change fails loudly instead of corrupting behaviour |
| D16 | Attack operations are pure functions over **in-memory bytes**; the service owns all persistence | Operations cannot write to the original or any path; outputs are uniformly hashed, decoded in isolation, and stored |
| D17 | Invalid request → 422 and nothing recorded; inapplicable to this image → recorded `FAILED`; undecodable output → `CORRUPTED_OUTPUT` | Experiment records reflect real attempts, so success rates in M5 are meaningful |
| D18 | JPEG/PNG metadata edits are done **losslessly** at container level (segments/chunks), with ExifTool only for WebP/TIFF | A metadata experiment must change only metadata, so that "hash changed, pixels identical" can be demonstrated |
| D19 | Random operations (noise, corruption) take a seed; a generated seed is written back into the recorded parameters | Every experiment is reproducible from its record |
| D20 | Registered originals are re-hashed before each attack | Detects tampering with the trusted store itself (audit event `ORIGINAL_INTEGRITY_FAILURE`) |

### 4.2 Decisions added in Milestone 3

| # | Decision | Rationale |
|---|---|---|
| D21 | Schema v3 adds `images.perceptual_hash`; a **data-preserving** migration v2→v3 with a backfill through the isolated decoder | Milestone 2 data survives the upgrade; v0 (Milestone 1) databases are still refused |
| D22 | The isolated worker also computes the dHash and the metadata summary | All parsing of untrusted files stays in the sandboxed process |
| D23 | Invalid submissions are *recorded* as INVALID_FILE (unlike registration, which rejects with 415/422) | A verification attempt is evidence even when the file is bad |
| D24 | Classification is a small pure function with fixed precedence; evidence is computed separately and is not an input | Makes "evidence never overrides the hash" structural, and testable as a table |
| D25 | Lab-version resolution is allowed but labelled (`resolution: lab_version`) with a note | Honest about what a hash can and cannot link; evaluation can separate it from explicit-reference results |
| D26 | Difference images are rendered on demand, not stored | No extra storage or schema; always consistent with the stored files |
| D27 | Pillow's process-wide `MAX_IMAGE_PIXELS` is never modified at request time; pixel limits are checked explicitly | Found by a test: the global leaked between callers |

### 4.3 Decisions added in Milestone 4

| # | Decision | Rationale |
|---|---|---|
| D28 | Reports are generated **on demand** from the database and stored files (JSON, printable HTML, CSV); they are not persisted in `storage/reports/` | Always consistent with the records, with no stale copies; the `reports/` area stays reserved for future archived exports |
| D29 | HTML reports are self-contained: escaped values, images embedded as `data:` PNG thumbnails, strict CSP (`default-src 'none'; img-src data:`), no scripts | Safe to open, save, print and share outside the app; untrusted file names cannot inject markup |
| D30 | CSV exports neutralise values starting with `= + - @` (tab, CR) | Prevents spreadsheet formula injection via user-controlled file names |
| D31 | The attack form is generated from each operation's JSON Schema (`GET /api/attacks`); the server still validates | One source of truth for 20 operations; client checks only speed up feedback |
| D32 | "Verify this output" downloads the experiment output in the browser and submits it as an upload | Exercises the real submission path (the same as a user uploading a file) instead of a privileged shortcut |
| D33 | Settings are read-only server info plus a per-browser API token; server configuration stays in environment variables | Changing security limits at runtime from a browser would be an unnecessary attack surface |
| D34 | UI acceptance test (Playwright) runs isolated servers on spare ports with a throwaway data directory | The §17 demonstration is repeatable, automated and cannot touch real data |

### 4.4 Decisions added in Milestone 5

| # | Decision | Rationale |
|---|---|---|
| D35 | The evaluation drives the real application through its HTTP API (in-process client) on throwaway instances | Measures the system as users meet it, not internal functions; no network noise in timings |
| D36 | Ground truth is decided by the harness (byte comparison, separate decode), never by the system | Avoids circular evaluation |
| D37 | Three verification modes (explicit reference, automatic in lab, automatic outside lab on a fresh instance) | Separates what the hash proves from what lab bookkeeping adds |
| D38 | Rates are reported with 95 % Wilson intervals; reports are generated from `metrics.json` only | A finite 100 % is not "perfect"; no hand-entered numbers |
| D39 | Generated dataset by default; user images supported | Reproducible and permission-free; real photos can be evaluated without code changes |
| D40 | Docker test image runs as non-root, read-only, without network; proxy CA only as a build secret | Isolation as specified; nothing environment-specific is baked into the image |

### 4.5 Decisions added in Milestone 6

| # | Decision | Rationale |
|---|---|---|
| D41 | Report chapters in Markdown with Mermaid diagrams, built into Word with pandoc | Readable in the repository, diffable, and still deliverable as a single document |
| D42 | The ER diagram is generated from the SQLAlchemy models | The diagram cannot drift from the implemented schema |
| D43 | Every measured number in the report is copied from the generated evaluation report and checked by script; figures are screenshots of the running system | No fabricated or hand-adjusted results |
| D44 | The demonstration runs on a separate, freshly created data directory | Repeatable demo; never touches real data |

### 4.6 Decisions added for the attacker/defender separation

| # | Decision | Rationale |
|---|---|---|
| D45 | Separate attacker, defender and instructor workspaces in the UI, each with its own routes, navigation and dashboard; no links cross between attacker and defender | The two roles are opposing parties; the interface should not let one drift into the other's tools |
| D46 | Server-enforced roles through three distinct bearer tokens (attacker, defender, admin), checked per endpoint; 401 without a valid token, 403 for the wrong role; no tokens = local-lab mode with UI-only separation, stated in the UI | Separation must not depend on the frontend; tokens are enough for a lab exercise without building an account system |
| D47 | The defender role never uses the lab's records, never sees attack versions or their count, and gets only defensive dashboard data and activity | Otherwise the system would tell the defender how the file was produced, which a real defender cannot know |
| D48 | The tampered file passes from attacker to defender as a download and an upload; protected files are fetched with the token (`AuthImage`, authorised downloads) | Mirrors a real hand-over; `<img>` and links cannot carry bearer tokens |

## 5. Reference resolution and classification (designed now, implemented in M3)

Order used when a file is submitted for verification:

1. Validate the file (size, magic, isolated decode). Failure → **INVALID_FILE** (hash still recorded when
   bytes were received, as evidence).
2. Resolve the trusted reference:
   1. explicit `reference_image_id` supplied by the user, else
   2. exact SHA-256 match against signed trusted references, else
   3. exact SHA-256 match against a recorded lab-generated version (`image_versions`) → its original, else
   4. none → **UNKNOWN** (never MODIFIED without a reference).
3. Verify the reference's Ed25519 signature and the DB/record consistency. Failure → **REFERENCE_UNTRUSTED**.
4. Compare submitted SHA-256 to the signed SHA-256: equal → **AUTHENTIC**, different → **MODIFIED**.
5. Supplementary evidence only (dimensions, format, metadata diff, pixel-difference %, difference image):
   it is shown alongside but **never changes** the classification.

## 6. Milestones

| Milestone | Content | Exit criterion |
|---|---|---|
| **M1 Foundation** | Repo layout, config, SQLite + full schema, storage service, SHA-256 utility, upload validation with isolated decoder, Ed25519 key management, image registration API, frontend scaffold with registration and image browsing | Backend tests green; frontend type-checks and builds; register → view works end to end |
| **M2 Offensive engine** | Six attack categories, each a pure function `bytes/image → new bytes`, outputs stored as versions, experiment records, REST endpoints, tests incl. original-preservation | Every attack tested; originals byte-identical after all attacks |
| **M3 Defensive engine** | Verification pipeline (§5), classification, signature + consistency verification, evidence and comparison, verification records, tests | All classification paths tested incl. tampered reference |
| **M4 Integration** | Offensive lab UI, verification UI, comparison view, dashboard, reports (JSON/CSV export), settings | Acceptance demo (§17 of brief) works through the UI |
| **M5 Evaluation** | Labelled dataset generator, metrics (detection rate, FPR, FNR, attack success rate, timings), Docker test runner | Results produced by a script and recorded verbatim |
| **M6 Academic** | Diagrams (Mermaid), full report chapters, demo script, defence material | Documentation complete, implemented vs future clearly separated |

---

## 7. Delivery reports

* Milestone 1 — `docs/milestones/milestone-1.md`
* Milestone 2 — `docs/milestones/milestone-2.md` (attack catalogue: `docs/OFFENSIVE_ENGINE.md`)
* Milestone 3 — `docs/milestones/milestone-3.md` (pipeline and evidence: `docs/DEFENSIVE_ENGINE.md`)
* Milestone 4 — `docs/milestones/milestone-4.md` (integration, UI, reports, acceptance test)
* Milestone 5 — `docs/milestones/milestone-5.md` (evaluation: `docs/EVALUATION.md`)
* Milestone 6 — `docs/milestones/milestone-6.md` (report: `docs/report/`, demo: `docs/DEMO.md`, defence: `docs/defense/`)
* Attacker/defender separation — `docs/milestones/role-separation.md` (details: `docs/ROLE_SEPARATION.md`)
