# 5. Implementation

## 5.1 Implementation methodology

The system was built incrementally in six milestones, each with an explicit exit criterion. A milestone was
closed only when its criterion held and its report recorded honest test results and outstanding issues. The
reports are in `docs/milestones/`.

| Milestone | Content | Exit criterion |
|---|---|---|
| M1 Foundation | Storage, SHA-256, upload validation with an isolated decoder, schema, Ed25519 signing, registration, frontend scaffold | Register → view works end to end; tests green |
| M2 Offensive engine | 20 operations, experiment records, versions | Originals byte-identical after every attack |
| M3 Defensive engine | Verification, classification, reference verification, evidence | Every classification path tested, including tampered references |
| M4 Integration | All UI pages, reports, exports | The §17 acceptance demonstration passes in a real browser |
| M5 Evaluation | Labelled dataset, metrics, Docker test runner | Results generated from data, with confidence intervals |
| M6 Documentation | Diagrams, report, demonstration, defence material | Every documentation item of the brief present; numbers checked against generated results |

Practices applied in every milestone:

1. **Design decisions recorded with their rationale.** Forty-eight decisions, D1–D48, are listed in
   `docs/IMPLEMENTATION_PLAN.md`.
2. **Automated tests written with each feature.** They test behaviour at the HTTP boundary as well as in
   units.
3. **Manual end-to-end checks** against the real server (`uvicorn`, `curl`, a headless browser), in addition
   to the in-process tests.
4. **Fault injection** ("mutation checks"). Each key safeguard was deliberately disabled once to confirm that
   a test fails. Examples: the original re-hash check, the signature check, DB/record consistency, the
   UNKNOWN rule, and the harness's own detection logic (§6.1.3).
5. **Visual review** of every UI page at desktop and phone widths.

Defects found this way and fixed, rather than worked around:

| Milestone | Defect | Fix |
|---|---|---|
| M1 | FastAPI turns exceptions raised while reading a request body into HTTP 400, which would have hidden the size limit | The streaming limit raises an HTTP 413 exception type that FastAPI passes through |
| M2 | ExifTool refuses `-all=` on TIFF and, with `-m`, silently leaves the file unchanged | TIFF metadata removal deletes an explicit tag list; any unchanged output is reported as identical |
| M3 | The pixel limit was set via Pillow's process-wide `MAX_IMAGE_PIXELS`, which leaked between callers (found by a test) | Explicit per-call pixel check; the global is never modified |
| M4 | Chart legend and tooltip coloured by series and out of stack order; animation hid bars in screenshots | Text-coloured, stack-ordered legend and tooltip; animation disabled |
| M5 | The evaluation crashed: two tamper scenarios pointed at the same forged hash (unique constraint). A shell pipeline then hid the failure status | Distinct forgery per scenario plus a regression test; `pipefail` for long runs |
| Role separation | An empty token (`SecretStr("")` is falsy) slipped past validation (found by a test); in local-lab mode the defender dashboard listed attack events (found in screenshot review) | Explicit `is not None` check; summary `scope` parameter that narrows but never widens what a role may see |

## 5.2 Technology stack

| Component | Technology (pinned version) | Role |
|---|---|---|
| Language | Python 3.12 | Backend, evaluation |
| Web framework | FastAPI 0.165.0, Uvicorn 0.55.0, python-multipart 0.0.34 | REST API, OpenAPI documentation |
| Validation | Pydantic 2.14.4, pydantic-settings 2.16.3 | Request, response and parameter schemas; configuration |
| Persistence | SQLAlchemy 2.1.9 on SQLite | ORM, constraints, transactions |
| Imaging | Pillow 13.0.0; ExifTool (optional) | Decoding, attacks, comparison |
| Cryptography | Python `hashlib` (SHA-256); `cryptography` 50.0.2 (Ed25519) | Fingerprints, signatures |
| Frontend | React 19.3.1, React Router 7.18.7, TypeScript 7.0.2, Vite 8.4.0, Tailwind CSS 4.3.5, Lucide 1.85.0, Recharts 3.11.3 | User interface |
| Testing | pytest 9.2.0, httpx 0.29.0, Vitest 5.1.2, Playwright 1.63.0, Docker | Unit, API, UI and container tests |

Code size: 5,505 lines of backend application code, 1,242 lines of evaluation harness, 2,403 lines of backend
tests and 3,172 lines of frontend source.

## 5.3 Offensive module

### 5.3.1 Design principles

* **Operations are pure functions over in-memory bytes:** `(context, parameters) → new bytes`. They never
  receive a filesystem path, so they cannot write to the original or to unrelated files (D16).
* **One service owns all side effects.** `services/attacks.py` re-hashes the original against its registered
  SHA-256 before every attack, stores the output under a new random name, checks it in the isolated decoder,
  and records the experiment, version and audit event in one transaction.
* **Request errors and experimental outcomes are kept apart (D17).** A malformed request is rejected (422) and
  not recorded. An attempt that cannot be applied to a particular image is recorded as FAILED. An output that
  no longer decodes is recorded as CORRUPTED_OUTPUT.
* **Reproducibility (D19).** Random operations take a seed; a generated seed is written back into the
  recorded parameters.
* **One source of truth for parameters.** Each operation's Pydantic model serves validation, the catalogue
  endpoint (JSON Schema) and the automatically generated UI form.

### 5.3.2 Operations

| Category | Operations | Notes |
|---|---|---|
| Pixel manipulation | set pixels, rectangle, circle, brightness, contrast, saturation, uniform or salt-and-pepper noise | Alpha channels preserved; EXIF/ICC carried over on re-encode |
| Geometric | crop, resize, rotate, horizontal and vertical flip | 90° multiples use exact transposition; output pixel limit enforced |
| Replacement | replace with another registered image | Both IDs recorded |
| Metadata | set description, artist, copyright, software, timestamps; remove metadata | Lossless for JPEG/PNG; ExifTool for WebP/TIFF |
| Compression and format | JPEG recompression (quality, subsampling); conversion between six formats | Transparency flattened for JPEG; GIF palette-quantised |
| Binary | modify a byte (XOR or set), truncate, corrupt N bytes in a region | Outputs may no longer decode |

### 5.3.3 Experiment records

Every attempt stores the fields the brief requires:

* ID, original image ID (plus the replacement image ID where relevant);
* category and operation;
* the parameters actually used;
* original and modified SHA-256;
* timestamp, execution status and error message.

The output's location is stored in `image_versions.file_path` and exposed only as a download URL. An extra
`result_details` field records the observed outcome: re-encoding, preserved metadata, output dimensions,
decodability, duration and operation-specific facts.

![Figure 5.1 – Offensive laboratory](figures/fig-02-offensive-lab.png)

*Figure 5.1 – Attack lab in the attacker workspace after a rectangle attack: a configuration form generated
from the operation's schema, before/after fingerprints, previews, and the "Download tampered file" hand-over.*

### 5.3.4 Lossless metadata manipulation

Re-saving an image through an imaging library would re-encode its pixels, so a "metadata attack" would also
change pixel data. `offensive/containers.py` therefore parses JPEG marker segments and PNG chunks:

* For JPEG it replaces or inserts the APP1 Exif block, and on removal drops APP1–APP13, APP15 and COM
  segments. APP0 (JFIF) and APP14 (Adobe) are kept because they affect decoding. The ICC profile is kept by
  default.
* For PNG it writes `tEXt`/`tIME` chunks, and updates `eXIf` if present, recomputing CRCs.

The entropy-coded image data is copied byte for byte. Tests check that pixels are identical while the
SHA-256 changes. This is the property behind the experimental finding in §6.4.4.

## 5.4 Defensive module

### 5.4.1 Registration and trusted references

Registration runs as follows:

1. Stream the upload with a size limit, hashing it at the same time.
2. Detect the format from its magic bytes.
3. Fully decode the file in the isolated worker, which also returns a perceptual hash and a metadata summary.
4. Reject duplicates.
5. Copy the file into `originals/` with exclusive create and make it read-only (0444).
6. Re-hash the stored copy.
7. Build and sign the canonical record.
8. Commit the image, the reference and an audit event in one transaction, removing the stored file on
   failure.

The **canonical record** is JSON with sorted keys and no insignificant whitespace, in ASCII. It contains the
schema ID, the algorithms, the image ID, SHA-256, size, format, MIME type, dimensions, original file name,
registration time and signing key ID. The exact signed string is stored, so verification never depends on
re-serialisation.

The **signing key** is an Ed25519 key in a PKCS#8 file, created with mode 0600 by exclusive create (never
overwritten), optionally passphrase-encrypted, and kept apart from the database. The private key is held in a
private attribute and never serialised. The public key is published at `/api/keys/public`.

![Figure 5.2 – Registration](figures/fig-01-registration.png)

*Figure 5.2 – Registration result: server SHA-256 matching the browser-computed SHA-256, the detected format,
and the signed canonical record.*

### 5.4.2 Verification pipeline

The pipeline follows the activity diagram (Figure 4.3). Two choices are central:

* **The fingerprint used for decisions is the one inside the signed record (D10)**, not a database column.
  An attacker who edits `images.sha256` without the key is detected by the consistency check; one who edits
  the record is detected by the signature check.
* **Reference resolution is labelled.** The record shows whether the reference was named explicitly, matched
  by exact registered SHA-256, or linked through a lab experiment record. Results can then be interpreted
  correctly, and the evaluation can separate the cases (§6.3).

### 5.4.3 Classification

`defensive/classification.py` is a small pure function whose inputs are file validity, whether a reference
was found, whether it is trusted, and the two digests. Supplementary evidence is not an input to it, so
"evidence never overrides the hash" is guaranteed by the code's structure, not just by convention (D24).
Each class carries a plain-language explanation. AUTHENTIC explicitly states that it does not mean safe or
truthful.

![Figure 5.3 – MODIFIED result](figures/fig-03-verification-modified.png)

*Figure 5.3 – In the defender workspace, verification of the handed-over file (lab records enabled,
local-lab mode): MODIFIED, valid signature, how the reference was found, and reference/submission/difference
previews.*

### 5.4.4 Supplementary evidence

`defensive/comparison.py` computes:

* metadata differences (EXIF, PNG text, ICC, XMP, DPI);
* pixel statistics: differing pixels, pixels differing by more than 8 levels, mean and maximum difference, and
  the changed region;
* a difference image (a dimmed reference with changes in red, rendered on demand);
* the dHash distance;
* for UNKNOWN results, visually similar registered images.

Both inputs have already passed the isolated decoder.

![Figure 5.4 – Metadata-only change](figures/fig-04-metadata-evidence.png)

*Figure 5.4 – Evidence for a metadata-only attack: 0 of 153,600 pixels differ and the perceptual distance is
0, yet the file is MODIFIED; the changed EXIF field is shown.*

![Figure 5.5 – Untrusted reference](figures/fig-09-reference-untrusted.png)

*Figure 5.5 – A reference record altered in the database without the key: the signature check and the
consistency check both fail, with specific reasons.*

### 5.4.5 Isolated decoding

`core/decode_worker.py` runs as `python -I -B` in a new process for every untrusted file. Before importing
Pillow it sets:

* `RLIMIT_AS` (1 GiB by default);
* `RLIMIT_CPU`;
* `RLIMIT_FSIZE = 0`.

It also turns Pillow's decompression-bomb warning into an error, restricts Pillow to the six allowed formats,
and runs `verify()` followed by a full `load()`. The parent process enforces a wall-clock timeout. The worker
returns only JSON (format, dimensions, mode, frames, perceptual hash and metadata summary), so the untrusted
parsing never happens in the API process.

## 5.5 Separate attacker and defender interfaces

The start page offers three workspaces (Figure 5.0). Each has its own navigation, dashboard and colour, and no
link crosses from one to the other:

| Workspace | Pages | Role allowed |
|---|---|---|
| Attacker (red team) | dashboard, targets, attack lab, experiments | attacker, admin |
| Defender (blue team) | dashboard, register, trusted references, verify, verification reports | defender, admin |
| Instructor overview | combined dashboard, all reports | admin |

Enforcement is on the server (`api/deps.py`). Each request's bearer token is matched in constant time against
the three role tokens, and every endpoint declares which roles it admits. The UI asks `GET /api/auth/whoami`
which workspaces to unlock, but the server's 401/403 decides; the UI never grants access on its own.

Three information flows needed explicit handling so the defender cannot learn what the attacker did:

* **Lab records are never used for the defender role.** A handed-over tampered file is therefore UNKNOWN until
  the defender names the expected image, or follows the perceptual-similarity hint. This is the realistic
  situation measured as mode C in the evaluation.
* **Attack versions and their count are hidden** from the defender.
* **Dashboards and recent activity are scoped** to the caller's side.

The attacker hands over a file by downloading it; the defender uploads it. Browsers do not send bearer tokens
for `<img>` elements or download links, so protected images, reports and downloads are fetched with the token
and shown from object URLs (`AuthImage`, `downloadAuthorized`, `openAuthorized`).

Without role tokens (local-lab mode) the server cannot tell the roles apart. The workspaces stay separated in
the interface, and a banner states that the roles are not enforced.

![Figure 5.6 – Workspace selection](figures/fig-12-workspace-selection.png)

*Figure 5.6 – Start page: attacker workspace, defender workspace and instructor overview (local-lab mode).*

![Figure 5.7 – Attacker dashboard](figures/fig-13-attacker-dashboard.png)

*Figure 5.7 – Attacker dashboard: only offensive figures and activity.*

![Figure 5.8 – Defender dashboard](figures/fig-14-defender-dashboard.png)

*Figure 5.8 – Defender dashboard: only verification outcomes and defensive activity.*

## 5.6 Reporting

Reports are generated on demand (D28):

* **JSON**;
* **printable HTML**: self-contained, with embedded thumbnails and a strict CSP;
* **CSV histories**, with spreadsheet-formula neutralisation.

![Figure 5.9 – Instructor overview](figures/fig-07-dashboard.png)

*Figure 5.9 – Instructor overview: both sides' totals, verification results by classification, attack-category
statistics (chart with a table view) and recent audit activity.*

![Figure 5.10 – Reports](figures/fig-08-reports.png)

*Figure 5.10 – Reports page with filters, printable per-record reports and CSV export.*
