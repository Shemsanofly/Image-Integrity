# Milestone 2 — Offensive Engine: Delivery Report

**Date:** 2026-12-01
**Scope (from the plan):** implement each attack independently, preserve originals, save modified
versions, record experiments, write tests.

## 1. What was implemented

### Attack operations (`backend/app/offensive/`)

There are 20 operations across the six specified categories. The full parameter reference is in
[`docs/OFFENSIVE_ENGINE.md`](../OFFENSIVE_ENGINE.md).

| Category (`attack_type`) | Operations | Specification items covered |
|---|---|---|
| `pixel` | `set_pixels`, `draw_rectangle`, `draw_circle`, `adjust_brightness`, `adjust_contrast`, `adjust_saturation`, `add_noise` | all 6 (selected pixels, rectangles/circles, brightness, contrast, saturation, noise) |
| `transform` | `crop`, `resize`, `rotate`, `flip_horizontal`, `flip_vertical` | all 5 |
| `replace` | `replace` | replacement with another registered image; both IDs recorded |
| `metadata` | `set_fields`, `remove_metadata` | EXIF change, removal, description, author/creator, timestamps |
| `compression` | `jpeg_recompress`, `convert_format` | configurable JPEG quality, PNG→JPEG, JPEG→PNG, other conversions |
| `binary` | `modify_byte`, `truncate`, `corrupt` | all 3; undecodable results recorded as corrupted samples |

Design points:

* **Pure operations (D16).** Each operation receives the original's bytes in memory and returns new bytes.
  It never gets a filesystem path, so it cannot write to the original or to any unrelated file.
* **Lossless metadata attacks (D18).** For JPEG and PNG, a small container parser (`containers.py`) rewrites
  only the EXIF/APPn segments or the text/time chunks. The entropy-coded image data is copied byte-for-byte,
  so tests can show the SHA-256 changes while the decoded pixels are identical. ExifTool, if installed,
  handles WebP and TIFF. GIF and BMP are reported as unsupported, since they have no EXIF container.
* **Reproducibility (D19).** Noise and corruption take a seed. If none is given, one is generated and written
  back into the recorded parameters.
* **Controlled re-encoding.** Pixel and geometric operations re-encode in the source format and carry EXIF
  and ICC data over where the format supports it. `result_details` records which metadata was preserved.

### Orchestration (`backend/app/services/attacks.py`)

1. Validate the operation and parameters with per-operation Pydantic models (unknown fields are rejected).
2. Load the original into memory and **re-verify its SHA-256 against the registration** (D20). If it
   differs, record a FAILED experiment and an `ORIGINAL_INTEGRITY_FAILURE` audit event.
3. Run the operation. If it cannot be applied to this image, record FAILED with the reason (D17).
4. Store the output in `storage/versions/` under a fresh random name (exclusive create) and check it with
   the **isolated, resource-limited decoder**: SUCCESS if it decodes, CORRUPTED_OUTPUT if not.
5. Save the experiment, the image version and an audit event in one transaction. If the transaction fails,
   the stored file is removed.

### API (`backend/app/api/attacks.py`)

`GET /api/attacks` (catalogue + JSON Schemas), `POST /api/attacks/{pixel|transform|replace|metadata|compression|binary}`,
`GET /api/attacks/experiments` (filters: image, type, status), `GET /api/attacks/experiments/{id}`,
`GET /api/attacks/experiments/{id}/output`. Corrupted outputs are served as `application/octet-stream`
attachments. Mutating endpoints honour `IIS_API_TOKEN`. `GET /api/images/{id}/versions` now includes the
attack type, operation, status and output URL.

### Schema and operations

* New column `attack_experiments.result_details` (observed outcome, separate from input parameters).
* **Schema versioning (D15):** `PRAGMA user_version = 2`. An older database is refused at startup with
  instructions, and `scripts/reset_dev_data.sh` resets development data while keeping the signing key.
  **A Milestone 1 database must be reset** (`./scripts/reset_dev_data.sh`).
* New setting `IIS_MAX_ATTACK_OUTPUT_BYTES` (default 100 MiB).

### Frontend

The image detail page's "Modified versions" table now shows the attack, status, format, size and a link to
each output. The interactive offensive laboratory UI is scheduled for Milestone 4 (integration), as planned.

## 2. Files

Created:

```
backend/app/offensive/{__init__,base,containers,pixel,geometric,replacement,metadata,compression,binary,exiftool}.py
backend/app/services/attacks.py
backend/app/schemas/attack.py
backend/app/api/attacks.py
backend/tests/test_offensive_engine.py
backend/tests/test_attacks_api.py
docs/OFFENSIVE_ENGINE.md
docs/milestones/milestone-2.md
scripts/reset_dev_data.sh
```

Modified:

```
backend/app/main.py                 (attacks router)
backend/app/core/config.py          (max_attack_output_bytes)
backend/app/database/session.py     (schema version guard)
backend/app/models/experiment.py    (result_details)
backend/app/api/images.py           (versions include attack info)
backend/app/schemas/image.py        (version fields)
frontend/src/types/api.ts
frontend/src/pages/ImageDetailPage.tsx
README.md  .env.example  docs/IMPLEMENTATION_PLAN.md (decisions D15–D20)
```

## 3. Test results (actual output, `./scripts/test.sh`)

**Backend: 146 passed, 0 failed** (about 13 s), with ExifTool 12.76 installed. With ExifTool removed from
`PATH`: **144 passed, 2 skipped** (the two ExifTool-only tests); the "ExifTool missing" path is covered by
its own test either way.

| File | Tests | Highlights |
|---|---|---|
| `test_offensive_engine.py` (new) | 49 | each operation's exact effect (changed pixel set, fill colours, mean brightness, greyscale at saturation 0, alpha preserved, bounded and seeded noise, exact 90° permutation, flips); JPEG container round-trip is byte-identical; **metadata edits leave pixels and scan data identical**; PNG CRCs valid; ExifTool WebP/TIFF set+remove; recompression keeps EXIF; PNG↔JPEG; alpha flattening; conversion to all formats; byte XOR touches exactly one byte; corruption changes exactly N bytes in the region, reproducibly; source bytes never mutated by any operation; preconditions and parameter validation |
| `test_attacks_api.py` (new) | 26 | experiment record has every specified field; version stored and downloadable with matching hash; **all 19 non-replacement operations on PNG and JPEG originals, plus replacement, leave both originals byte-identical and read-only**; replacement records both IDs; truncation → CORRUPTED_OUTPUT served as attachment; seed reproducibility via API; identical output reported honestly; 9 invalid requests → 422 with nothing recorded; precondition → FAILED with no file; **tampered original detected**; list filters; output size limit; token enforcement; no storage paths in responses; outdated schema refused |
| Milestone 1 files | 71 | unchanged, all passing |

**Checking that the tests can fail:** I temporarily (a) disabled the original re-hash check and (b) made
the service write attack output into the original file. The tamper-detection test and the
original-preservation test each failed as expected, and passed again after the code was restored.

**Frontend:** type-check clean, vitest 10 passed, production build OK.

**Manual end-to-end check:** with the real uvicorn server, I registered a JPEG and ran rectangle,
metadata, truncation and conversion attacks with curl. The results were SUCCESS, SUCCESS (lossless segment
rewrite), CORRUPTED_OUTPUT and SUCCESS. The UI's detail page listed all four versions. The original's
displayed SHA-256 still matched `sha256sum` of the uploaded file, and the server log showed no errors.

**Format coverage run (all 22 attack cases on all 6 formats):** every non-FAILED outcome was produced
without errors. FAILED outcomes occurred only where intended: JPEG recompression of non-JPEG sources,
conversion to the same format, and metadata on GIF/BMP. Some corrupted WebP, TIFF and BMP files still
decoded and were correctly recorded as SUCCESS.

## 4. Outstanding issues and limitations

1. **The development database must be reset** after upgrading from Milestone 1 (schema version 2). The app
   refuses to start on an old database and names the reset script.
2. **JPEG EXIF thumbnail:** re-serialising the EXIF block through Pillow does not keep an embedded IFD1
   thumbnail. This is recorded in `result_details.note`.
3. **GIF and BMP metadata attacks** are not supported (no EXIF container); they are recorded as FAILED with
   the reason.
4. **ExifTool's TIFF behaviour:** ExifTool refuses `-all=` on TIFF, so TIFF removal deletes an explicit list
   of descriptive tags and metadata directories. Unusual private tags may remain.
5. **Multi-frame sources:** pixel and geometric operations process and save the first frame only (noted in
   `result_details`).
6. **In-process decoding of originals:** operations decode registered originals in the API process. These
   files already passed the isolated decoder at registration, and every output is re-checked in isolation.
   A fully sandboxed attack worker would be stronger; it is listed as a possible improvement.
7. **No offensive lab UI yet:** attacks are available through the API and `/docs`; the UI comes in
   Milestone 4.
8. The Starlette/httpx `TestClient` deprecation warning from Milestone 1 remains (third-party).

## 5. How to run

If you ran Milestone 1 before, reset the development data first:

```bash
./scripts/reset_dev_data.sh
```

```bash
./scripts/run_backend.sh
```

```bash
./scripts/run_frontend.sh
```

```bash
./scripts/test.sh
```

Example attack from the command line (replace the ID with one returned by registration):

```bash
curl -s -X POST http://127.0.0.1:8000/api/attacks/pixel -H 'Content-Type: application/json' -d '{"image_id":"<IMAGE_ID>","operation":"draw_rectangle","parameters":{"x":10,"y":10,"width":50,"height":30}}'
```
