# 4. System Design

All diagrams are kept as Mermaid sources in `docs/report/diagrams/*.mmd` and rendered with
`scripts/render_diagrams.sh`. The ER diagram is **generated from the ORM models**
(`scripts/generate_er_diagram.py`), so it always matches the implemented schema.

## 4.1 Architecture

![Figure 4.1 – System architecture](diagrams/architecture.svg)

*Figure 4.1 – System architecture (implemented components).*

The system is a single deployable web application with a strict layering:

| Layer | Responsibility | Package |
|---|---|---|
| Presentation | React single-page application; typed API client | `frontend/src` |
| HTTP | Routing, request validation, status codes, middleware (body-size limit, CORS, security headers, error envelope), **role check per endpoint** (attacker / defender / admin) | `backend/app/api` (`deps.py`), `core/middleware.py`, `main.py` |
| Use cases | Registration, attack orchestration, verification, reports, audit | `backend/app/services` |
| Offensive engine | 20 tampering operations as pure functions on in-memory copies; lossless container editing | `backend/app/offensive` |
| Defensive engine | Ed25519 signing, canonical records, reference verification, classification, comparison | `backend/app/defensive` |
| Core | Configuration, hashing, storage, upload validation, isolated decode worker | `backend/app/core` |
| Persistence | SQLAlchemy models on SQLite; files on disk | `backend/app/models`, `database` |

Two isolation boundaries carry the security design:

1. **The decode worker** runs as a separate process for every untrusted file (§4.7).
2. **The offensive engine** receives only bytes, never paths, so it cannot write to an original or to any
   other file.

Offensive and defensive responsibilities live in separate packages; the attack service has no access to the
signing key. The same separation runs through the interface and the API:

* **The attacker workspace and the defender workspace** are separate parts of the frontend, with their own
  navigation, dashboards and colour identity.
* **Role tokens** let the server enforce the separation on every endpoint. The full permission matrix is in
  `docs/ROLE_SEPARATION.md`.

## 4.2 Use cases

![Figure 4.2 – Use-case diagram](diagrams/use-case.svg)

*Figure 4.2 – Use-case diagram. Each role works in its own workspace. The tampered file passes from attacker
to defender outside the system, as it would in reality. The instructor (admin) may use both workspaces and the
combined overview.*

| Use case | Actor | Main success scenario | Alternative flows |
|---|---|---|---|
| UC1 Register image | Defender | Upload → validated → SHA-256 → stored read-only → signed reference → ID and fingerprint shown | Unsupported format (415), invalid image (422), too large (413), duplicate (409 with the existing ID) |
| UC3 Run controlled attack | Attacker | Choose image, category, operation, parameters → copy modified → version stored → experiment recorded | Invalid parameters (422, nothing recorded); inapplicable to this image (FAILED); output undecodable (CORRUPTED_OUTPUT); original altered on disk (FAILED + audit) |
| UC5 Verify submitted image | Defender | Upload (optionally naming the expected image) → classification with evidence → record stored | Invalid file (INVALID_FILE); no reference (UNKNOWN); reference fails checks (REFERENCE_UNTRUSTED) |
| UC6 Compare with reference | (included in UC5) | Metadata differences, pixel statistics, difference image, perceptual distance | Different dimensions, or the submission doesn't decode → only byte-level evidence |
| UC7 Check reference signature | Defender | Signature, key, canonical form and DB consistency all valid → trusted | Any check fails → untrusted, with reasons |
| UC9 Reports | Defender (verifications), Attacker (own experiments), Instructor (both) | Per-record report (JSON or printable HTML); CSV export of histories | Wrong role → 403 |
| Hand-over | Attacker → Defender | The attacker downloads the tampered file; the defender uploads it for verification | With the defender role the lab's records are never used: UNKNOWN unless the expected image is named (or chosen from the similarity hint) |
| Dashboards, history, settings | Each role | Role-specific dashboard (own side only), history, token and settings | — |

## 4.3 Activity diagrams

![Figure 4.3 – Verification activity](diagrams/activity-verification.svg)

*Figure 4.3 – Activity diagram for verification. Classification precedence is fixed:
INVALID_FILE > UNKNOWN > REFERENCE_UNTRUSTED > AUTHENTIC / MODIFIED. Evidence is collected after the decision
and cannot change it.*

![Figure 4.4 – Attack activity](diagrams/activity-attack.svg)

*Figure 4.4 – Activity diagram for an attack experiment. A malformed request is not an experiment (422). An
attempt that is understood but cannot be applied to this image is recorded as FAILED.*

## 4.4 Sequence diagrams

![Figure 4.5 – Registration sequence](diagrams/sequence-registration.svg)

*Figure 4.5 – Registration. The browser computes its own SHA-256 so the user can confirm the server received
exactly the selected bytes.*

![Figure 4.6 – Attack and verification sequence](diagrams/sequence-verification.svg)

*Figure 4.6 – Offensive output submitted to the defensive module. The frontend downloads the output and
uploads it again, so the lab follows the same path as any external submission.*

## 4.5 Database design

![Figure 4.7 – Entity-relationship diagram](diagrams/er-diagram.svg)

*Figure 4.7 – ER diagram generated from the SQLAlchemy models (schema version 3).*

| Table | Purpose | Key constraints |
|---|---|---|
| `images` | Registered originals (metadata only; files live on disk) | UUID PK; `sha256` UNIQUE + CHECK length 64; `stored_filename` and `file_path` UNIQUE; positive dimensions |
| `trusted_references` | Signed canonical record per image | `image_id` UNIQUE FK; stores the exact signed string, the base64 signature and the key ID |
| `image_versions` | Files produced by experiments | FK to the original; `experiment_id` UNIQUE FK; decodability flag |
| `attack_experiments` | Every attack attempt | FK to the original and (for replacement) the replacement image; CHECK on status; JSON parameters and result details |
| `verification_records` | Every verification | CHECK on classification and signature status; nullable reference FK; JSON evidence; processing time |
| `audit_logs` | Append-only security events | integer PK; event type; entity ID; JSON details |

Design rules:

* **No image bytes in SQLite.** Paths are stored relative to the storage root and never returned to clients.
* **Foreign keys are enforced.** SQLite needs `PRAGMA foreign_keys=ON`, which is set for every connection.
* **Schema versioning.** The version is held in `PRAGMA user_version`. Additive migrations run automatically
  (v2→v3); databases too old to migrate are refused at startup with instructions.

## 4.6 API design

The REST API has 25 operations in five groups (the six attack categories share one parameterised route,
`POST /api/attacks/{category}`). They are documented interactively at `/docs` (OpenAPI); the full list is
in the project README.

| Group | Endpoints |
|---|---|
| Images | `POST /api/images/register`, `GET /api/images`, `GET /api/images/{id}`, `…/versions`, `…/content` |
| Offensive | `GET /api/attacks`, `POST /api/attacks/{pixel,transform,replace,metadata,compression,binary}`, `GET /api/attacks/experiments`, `…/{id}`, `…/{id}/output` |
| Defensive | `POST /api/integrity/verify`, `GET /api/integrity/records`, `…/{id}`, `…/{id}/submission`, `…/{id}/difference`, `POST /api/integrity/verify-reference/{image_id}` |
| Reports | `GET /api/reports/summary`, `…/experiments/{id}`, `…/verification/{id}`, `…/export/{experiments,verifications}.csv` |
| System | `GET /api/health`, `GET /api/keys/public`, `GET /api/auth/whoami`, `GET /api/system/info` |

All errors share one envelope: `{"error": {"code", "message", "details"}}`.

## 4.7 Security design (threat model)

| Threat | Control | Tested by |
|---|---|---|
| Forged file presented as the original | SHA-256 compared with the fingerprint in the signed record | evaluation mode A (618/618 flagged) |
| Attacker edits a stored fingerprint or record in the database | Ed25519 signature over the canonical record, plus DB↔record consistency checks | 6 tamper scenarios (§6.4.3), unit tests |
| Attacker re-signs a record with their own key | Only the server's trusted key ID is accepted | `test_record_resigned_by_attacker_key_rejected` |
| Theft of the signing key | Key file 0600, outside the DB and storage, optional passphrase, never in responses or logs | `test_signing.py`; residual risk (§7.1) |
| Malformed image crashes or exhausts the server | Decoding in a separate process with memory, CPU and time limits; decompression-bomb limit | `test_image_validation.py` |
| Disguised file types, active content (SVG), dangerous decoders (EPS) | Magic-byte allow-list; Pillow restricted to six formats; signature and decoder must agree | `test_non_image_content_rejected` |
| Path traversal and overwriting files | Random names, strict `resolve()`, exclusive create, read-only originals | `test_storage.py` |
| Oversized requests | Body-size middleware and a streaming limit | `test_http_security.py` |
| Corrupted outputs rendered in the browser | Undecodable files served only as `application/octet-stream` attachments | `test_binary_truncation_recorded_as_corrupted_output` |
| Markup injection via file names in reports | HTML escaping; CSP `default-src 'none'` on reports | `test_html_reports_are_self_contained_and_escaped` |
| Formula injection via file names in CSV exports | Values starting with `= + - @` are prefixed | `test_csv_safe`, `test_csv_exports` |
| Information leakage in errors | Uniform envelope; generic 500 | `test_unhandled_errors_return_generic_message` |
| Unauthenticated requests | Role tokens; 401 without a valid token on every role-specific endpoint | `test_roles.py` |
| Attacker uses defensive functions (or vice versa) | Per-endpoint role check, 403 for the wrong role; separate workspaces in the UI | permission matrix in `test_roles.py`; `e2e/roles.spec.ts` |
| Defender learns how a file was produced | Lab records never used for the defender role; attack versions and their count hidden; dashboards and activity scoped to the caller's side | `test_red_blue_exercise_without_lab_records`, `test_defender_does_not_see_attack_versions`, `test_each_side_sees_only_its_own_summary_and_activity` |
| Tampering with the stored original on disk | Original re-hashed before every attack; reported separately during verification | `test_tampered_original_on_disk_is_detected` |

## 4.8 Storage layout

```
backend/
├── data/image_integrity.db         SQLite (metadata, records, audit log)
├── keys/reference_signing_key.pem  Ed25519 private key (0600; directory 0700)
├── keys/reference_signing_key.pub  public key (also at /api/keys/public)
└── storage/
    ├── originals/    registered originals, random names, read-only (0444)
    ├── versions/     attack outputs
    ├── submissions/  files submitted for verification (read-only evidence)
    ├── reports/      reserved (reports are generated on demand)
    └── tmp/          uploads in progress
```
