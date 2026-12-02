# 3. System Requirements

## 3.1 Stakeholders

| Stakeholder | Interest |
|---|---|
| Security analyst (primary user) | Registers originals, runs controlled attacks, reviews evidence and reports |
| Recipient / verifier | Checks whether a received image is the registered original |
| Organisation / system owner | Keeps reference records trustworthy and the signing key protected |
| Examiner / auditor | Needs reproducible experiments, an audit trail and honest reporting of limitations |

## 3.2 Operating requirements

| Item | Requirement | Notes |
|---|---|---|
| Server OS | Linux or macOS | Windows runs the application, but the decoder's memory and CPU limits (POSIX `resource`) are unavailable there; the time and pixel limits still apply |
| Python | 3.12 or newer | Verified on 3.12.3 |
| Node.js | 20 or newer (verified on 22) | Frontend build and development server |
| Hardware | 2+ CPU cores, 2 GB RAM, a few hundred MB disk plus stored images | Each isolated decode is limited to 1 GiB of address space by default |
| Browser | Current Chromium, Firefox or Safari | Web Crypto is used for browser-side hashing |
| Optional | ExifTool | Metadata attacks on WebP and TIFF |
| Optional | Docker | Isolated test execution |
| Optional | Playwright Chromium | Browser acceptance test |

## 3.3 Functional requirements

Status: **Implemented** = built and covered by automated tests. **Partial** = built with a stated restriction.

| ID | Requirement (from the brief) | Implementation | Verified by | Status |
|---|---|---|---|---|
| FR-01 | Register an image: validate it, detect its real format, compute SHA-256, assign an ID, store it securely, create a signed trusted reference, return ID and fingerprint | `services/registration.py`, `defensive/reference.py`, `defensive/signing.py` | `test_registration_api.py`, `test_signing.py` | Implemented |
| FR-02 | Reject re-registration of identical content | unique `images.sha256`, HTTP 409 with the existing ID | `test_duplicate_registration_returns_conflict` | Implemented |
| FR-03 | List and view registered images, their versions and content | `api/images.py` | `test_list_get_versions_and_content` | Implemented |
| FR-04 | Pixel manipulation: selected pixels, rectangles, circles, brightness, contrast, saturation, noise, with configurable parameters | `offensive/pixel.py` | `test_offensive_engine.py` (pixel tests), `test_attacks_api.py` | Implemented |
| FR-05 | Geometric transformations: crop, resize, rotate, horizontal and vertical flip | `offensive/geometric.py` | `test_crop_resize_rotate_dimensions`, `test_flips_mirror_pixels` | Implemented |
| FR-06 | Replacement with another uploaded image, recording both IDs | `offensive/replacement.py` | `test_replace_records_both_ids` | Implemented |
| FR-07 | Metadata manipulation: change EXIF fields, remove metadata, descriptions, author/creator, timestamps; ExifTool optional and its absence handled | `offensive/metadata.py`, `offensive/containers.py`, `offensive/exiftool.py` | `test_jpeg_set_fields_is_lossless_and_readable`, `test_png_*`, `test_exiftool_set_and_remove`, `test_webp_metadata_without_exiftool_fails_gracefully` | Partial: GIF/BMP have no EXIF container (recorded as FAILED); WebP/TIFF need ExifTool |
| FR-08 | JPEG recompression at configurable quality; PNG↔JPEG and other format conversions | `offensive/compression.py` | `test_jpeg_recompress_*`, `test_png_to_jpeg_and_back`, `test_convert_to_each_format` | Implemented |
| FR-09 | Controlled binary modification on copies: modify a byte, truncate, corrupt; undecodable outputs recorded as corrupted samples | `offensive/binary.py`, `services/attacks.py` | `test_modify_byte_*`, `test_corrupt_*`, `test_binary_truncation_recorded_as_corrupted_output` | Implemented |
| FR-10 | Never overwrite the registered original | in-memory operations, read-only originals, exclusive-create storage | `test_every_attack_preserves_original_byte_for_byte`, `test_never_overwrites_existing_file` | Implemented |
| FR-11 | Record every attack: ID, original ID, category, operation, parameters, original/modified SHA-256, output location, timestamp, status | `models/experiment.py`, `services/attacks.py` | `test_pixel_attack_creates_experiment_and_version` | Implemented |
| FR-12 | Verify a submitted image: validate, hash, find reference, verify signature, compare, record | `services/verification.py` | `test_verification_api.py` | Implemented |
| FR-13 | Classify as AUTHENTIC, MODIFIED, UNKNOWN, REFERENCE_UNTRUSTED, INVALID_FILE; never MODIFIED merely because unregistered | `defensive/classification.py` | `test_classification_table`, `test_unregistered_is_never_modified` | Implemented |
| FR-14 | Protect reference records with digital signatures and detect manipulated records | `defensive/reference_verification.py` | 9 tamper tests in `test_defensive_core.py`, `test_tampered_reference_gives_reference_untrusted` | Implemented |
| FR-15 | Comparison evidence: previews, dimensions, sizes, fingerprints, format, metadata differences, visual comparison, difference image, percentage of differing pixels | `defensive/comparison.py`, `VerificationResult.tsx` | `test_pixel_statistics_exact_counts`, `test_difference_image_marks_changed_pixels_red`, `test_metadata_differences` | Implemented |
| FR-16 | Store verification records and audit events | `models/verification.py`, `models/audit.py`, `services/audit.py` | audit assertions in API tests | Implemented |
| FR-17 | Reports: summary, per-experiment, per-verification; exportable | `services/reports.py`, `services/report_html.py`, `api/reports.py` | `test_reports_api.py` | Implemented |
| FR-18 | Frontend: dashboard, registration, offensive laboratory, verification, comparison, experiment history, reports, settings | `frontend/src/pages/*` | Playwright acceptance test, Vitest, visual review | Implemented |
| FR-21 | Separate interfaces for the attacker and the defender, with the separation enforced by the server | Attacker and defender workspaces (`frontend/src/workspaces.ts`, `RequireWorkspace.tsx`); role tokens and per-endpoint checks (`api/deps.py`); role-scoped summary, hidden attack versions, no lab records for the defender | `test_roles.py` (permission matrix for every endpoint × role), `e2e/roles.spec.ts`, `workspaces.test.ts` | Implemented (UI-only in local-lab mode) |
| FR-19 | Documented REST API with proper status codes and validation | FastAPI OpenAPI at `/docs`; uniform error envelope | status-code assertions across API tests | Implemented |
| FR-20 | Public key available; private key never exposed | `GET /api/keys/public` | `test_responses_never_expose_internal_paths`, `test_repr_does_not_leak_private_key` | Implemented |

## 3.4 Non-functional requirements

| ID | Category | Requirement | How it is met | Evidence | Status |
|---|---|---|---|---|---|
| NFR-01 | Security | File-size limits | ASGI middleware (declared and streamed size) plus a per-file limit while staging | `test_declared_content_length_over_limit_*`, `test_chunked_body_over_limit_rejected` | Implemented |
| NFR-02 | Security | Validate the actual format, never trust the extension | Magic-byte allow-list, which must agree with the decoded format | `test_format_is_detected_from_content_not_extension`, `test_signature_and_decoded_format_mismatch_rejected` | Implemented |
| NFR-03 | Security | Random internal names; path-traversal protection | 128-bit random names; `resolve()` admits only `<area>/<32 hex>.<ext>` within the root | `test_resolve_rejects_traversal_*` (8 payloads), symlink escape test | Implemented |
| NFR-04 | Security | Storage outside the public web directory | Files are served only through API endpoints by record ID | design; no static file mount | Implemented |
| NFR-05 | Security | Decode untrusted images in a resource-limited worker | Separate `python -I -B` process with RLIMIT_AS/CPU/FSIZE, a timeout and a decompression-bomb limit | `test_decoder_memory_limit_contains_large_decode`, `test_decompression_bomb_rejected`, `test_decoder_timeout_is_handled` | Implemented (POSIX) |
| NFR-06 | Security | No SVG or active content as trusted images | No signature on the allow-list; Pillow restricted to six formats (EPS is unreachable) | `test_non_image_content_rejected` | Implemented |
| NFR-07 | Security | Errors never expose paths or secrets | Uniform error envelope; generic 500 | `test_unhandled_errors_return_generic_message`, path-leak tests | Implemented |
| NFR-08 | Security | Authentication for mutating operations beyond a local lab | Role tokens (`IIS_ATTACKER_TOKEN`, `IIS_DEFENDER_TOKEN`, `IIS_API_TOKEN`) checked on every role-specific endpoint; 401 without a valid token, 403 for the wrong role | `test_roles.py`, `test_api_token_protects_registration` | Partial: one token per role, no individual accounts |
| NFR-09 | Security | Protect the signing key | PKCS#8 file, mode 0600, exclusive create, optional passphrase, separate from the database | `test_signing.py` | Implemented (key file; no HSM) |
| NFR-10 | Reliability | Transactions, keys and constraints | Foreign keys on, CHECK and UNIQUE constraints, one transaction per use case, file rollback on failure | `test_foreign_key_and_check_constraints_enforced`, rollback paths | Implemented |
| NFR-11 | Performance | Runs on an ordinary computer | Verification median 164.7 ms, p95 285.6 ms (4-core Xeon) | §6.4.5 | Implemented |
| NFR-12 | Usability | Responsive, professional, no unnecessary animation | Tailwind layout down to 390 px; icon + label badges; chart with table view; animations off | visual review at 1400 and 390 px | Implemented; no formal accessibility audit |
| NFR-13 | Maintainability | Modular, testable, typed | Layered packages; separate offensive and defensive packages; Pydantic and TypeScript types | 233 backend + 22 frontend tests | Implemented |
| NFR-14 | Portability | Run locally with documented commands; optional isolated tests | Setup, run and test scripts; Docker test image | README; container run (§6.2) | Implemented |
| NFR-15 | Reproducibility | Repeatable experiments | Seeded dataset and attacks; results generated from data | `python -m evaluation`; §6.3 | Implemented |
| NFR-16 | Simplicity | No unnecessary infrastructure | SQLite, single process, no Kubernetes, Redis or cloud services | architecture | Implemented |

## 3.5 Constraints and assumptions

* **Lab conditions.** The system is designed for a local lab or a trusted internal network. Without role tokens
  (local-lab mode) the attacker/defender separation exists only in the interface. Exposure to the internet
  would require individual user authentication and TLS termination (future work).
* **Permitted images.** Users must only register images they own or have permission to use. The evaluation
  uses procedurally generated images for this reason.
* **One trusted key.** Each server has one trusted signing key. Key rotation is not implemented.
* **Definitions.** "Authentic" means byte-identical to a registered file with a valid signed reference.
  Nothing more is claimed.
