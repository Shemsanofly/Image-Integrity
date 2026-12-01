# Milestone 3 — Defensive Engine: Delivery Report

**Date:** 2026-12-01
**Scope (from the plan):** SHA-256 verification, trusted reference lookup, Ed25519 signature
verification, classifications, evidence records, tests.

## 1. What was implemented

Full description: [`docs/DEFENSIVE_ENGINE.md`](../DEFENSIVE_ENGINE.md).

* **Verification pipeline** (`services/verification.py`), following §7.2: stage with size limit → SHA-256
  (timed) → isolated validation → keep a read-only submission copy → resolve reference → verify reference →
  classify → evidence → record and audit event in one transaction.
* **Reference resolution:** explicit `reference_image_id`, then exact registered SHA-256, then a recorded
  lab version. Each result is labelled with the rule used. Unregistered files are **UNKNOWN, never MODIFIED**.
* **Trusted-reference verification** (`defensive/reference_verification.py`): Ed25519 signature, trusted key
  ID, canonical form, schema, and consistency between the signed record and the database columns. The
  fingerprint used for decisions is the one **inside the signed record** (D10). The integrity of the stored
  original is reported separately.
* **Classification** (`defensive/classification.py`): the five specified classes, with a fixed precedence
  (INVALID_FILE > UNKNOWN > REFERENCE_UNTRUSTED > AUTHENTIC/MODIFIED) and a plain-language explanation for
  each. AUTHENTIC carries the "not a safety claim" note.
* **Supplementary evidence** (`defensive/comparison.py`), following §7.4: format, size, dimensions; metadata
  differences (added/removed/changed EXIF, PNG text, ICC, XMP, DPI); pixel statistics (differing and
  "significant" pixels, mean/max difference, changed bounding box); difference image; perceptual (dHash)
  distance; perceptually similar registered images for UNKNOWN results. None of these feed into the
  classification (D24).
* **Isolated worker extended** (D22): it now also returns the dHash and a metadata summary, so parsing of
  untrusted files stays sandboxed.
* **Schema v3 with a data-preserving migration** (D21): `images.perceptual_hash`, migrated from v2 with a
  backfill. Milestone 2 databases upgrade automatically; Milestone 1 databases are still refused with
  instructions.
* **Endpoints:** `POST /api/integrity/verify`, `GET /api/integrity/records`,
  `GET /api/integrity/records/{id}`, `GET …/{id}/submission`, `GET …/{id}/difference`,
  `POST /api/integrity/verify-reference/{image_id}`. POST endpoints honour `IIS_API_TOKEN`.
* **Bug found and fixed** (D27): the offensive engine and the comparison code set Pillow's process-wide
  `Image.MAX_IMAGE_PIXELS`. A new test exposed the global leaking between callers. Pixel limits are now
  checked explicitly and the global is never modified at request time.

No frontend changes in this milestone. The verification page, comparison view and offensive lab UI are
Milestone 4, as planned.

## 2. Files

Created:

```
backend/app/defensive/{reference_verification,classification,comparison}.py
backend/app/services/verification.py
backend/app/schemas/integrity.py
backend/app/api/integrity.py
backend/tests/{test_defensive_core,test_verification_api,test_integration_workflow}.py
docs/DEFENSIVE_ENGINE.md
docs/milestones/milestone-3.md
```

Modified:

```
backend/app/core/decode_worker.py       (dHash + metadata summary)
backend/app/core/image_validation.py    (DecodedImageInfo fields)
backend/app/database/session.py         (schema v3, additive migrations)
backend/app/models/image.py             (perceptual_hash)
backend/app/services/registration.py    (stores perceptual hash)
backend/app/offensive/base.py           (explicit pixel-limit check, D27)
backend/app/main.py                     (integrity router, perceptual-hash backfill)
README.md  docs/IMPLEMENTATION_PLAN.md (D21–D27)
```

## 3. Test results (actual output, `./scripts/test.sh`)

**Backend: 200 passed, 0 failed** (about 24 s) with ExifTool installed; **198 passed, 2 skipped** with
ExifTool removed from `PATH`.

| File | Tests | Covers (specification §13) |
|---|---|---|
| `test_defensive_core.py` (new) | 30 | classification truth table incl. "unregistered is never MODIFIED"; valid reference; **tampered record → signature fails**; **tampered DB columns (`images.sha256`, `trusted_references.sha256`, width, format) → consistency fails**; forged signature; record re-signed with an attacker's key; non-canonical record; missing reference row; corrupted stored original reported separately; exact pixel statistics; difference image colouring; metadata diff; Hamming distance; dHash similar for resized and different for different images; perceptual hash stored at registration; **v2→v3 migration keeps data and backfills** |
| `test_verification_api.py` (new) | 23 | unchanged copy → AUTHENTIC; pixel modification → MODIFIED with exactly 100 differing pixels for a 10×10 rectangle; **metadata change → MODIFIED with 0 % pixel difference**; metadata removal; recompression (perceptually similar, still MODIFIED); format conversion; rotation (dimension mismatch); **replacement detected when a reference is supplied**, and AUTHENTIC-as-itself without one; unregistered → UNKNOWN with a similar-image hint, MODIFIED once the reference is given; SVG/empty/broken PNG → INVALID_FILE served only as attachments; corrupted lab output → INVALID_FILE with reference evidence; **tampered reference → REFERENCE_UNTRUSTED**; attacker re-pointing DB hashes at a forgery → REFERENCE_UNTRUSTED; verify-reference endpoint; unknown explicit reference → 404 with nothing recorded; listing/filters; submission download; originals unchanged; token enforcement; no path leaks |
| `test_integration_workflow.py` (new) | 1 | the 11-step workflow of §13 through the HTTP API, also asserting acceptance criteria 1–14 of §17 at API level |
| Milestones 1–2 | 146 | all still passing |

**Checking that the tests can fail:** I injected three defects one at a time and confirmed each was caught
before restoring the code:

| Defect injected | Result |
|---|---|
| Ed25519 signature check disabled | 2 tests failed |
| DB-column/signed-record consistency check disabled | 3 tests failed |
| Unregistered files classified MODIFIED instead of UNKNOWN | 5 tests failed |

**Frontend:** unchanged; type-check clean, vitest 10 passed, build OK.

**Live server check:** I registered a 1600×1200 JPEG over HTTP and ran a noise attack. Verifying the
original gave AUTHENTIC (0 % pixel difference), and verifying the noisy output gave MODIFIED (94.9 % of
pixels differ). Total processing was about 0.2 s per verification and SHA-256 under 1 ms. These are
single runs on this machine, not evaluation results; systematic measurement is Milestone 5. The reference
check reported trusted with the original intact, and the server log showed no errors.

## 4. Outstanding issues and limitations

1. **Linking a modified file to its original requires either an explicit reference or a lab record.** A
   cryptographic hash cannot recognise "modified X" on its own. A file modified outside the lab, verified
   without selecting a reference, is UNKNOWN (with a perceptual-similarity hint). This is inherent to the
   approach and documented.
2. **Replacement without an expected reference:** a substituted file that is itself registered verifies as
   AUTHENTIC *for that other image*. The record shows which image matched.
3. **Single trusted key:** references signed by any other key are untrusted. Key rotation with a keyring of
   old public keys is future work.
4. **Perceptual hash** is a simple 64-bit dHash, robust to scaling and recompression but not to crops or
   rotations. It is only a hint.
5. **Comparison** decodes the reference and the submission in-process, after both passed the isolated
   decoder; it uses the first frame, in RGBA.
6. **Oversized submissions** are rejected with 413 and not recorded, consistent with the middleware limit.
7. **No verification UI yet** (Milestone 4); use the API or `/docs`.
8. The third-party Starlette/httpx test-client deprecation warning remains.

## 5. How to run

Milestone 2 databases are upgraded automatically on start. Milestone 1 databases need
`./scripts/reset_dev_data.sh`.

```bash
./scripts/run_backend.sh
```

```bash
./scripts/test.sh
```

Verify a file from the command line (optionally against an expected reference):

```bash
curl -s -F "file=@photo.jpg" -F "reference_image_id=<IMAGE_ID>" http://127.0.0.1:8000/api/integrity/verify
```
