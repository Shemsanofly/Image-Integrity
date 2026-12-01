# Milestone 1 — Foundation: Delivery Report

**Date:** 2026-12-01
**Scope (from the plan):** repository setup, backend and frontend configuration, SQLite, file storage, SHA-256
utility, image registration.

## 1. What was implemented

### Backend (FastAPI, Python 3.12)

* **Configuration** (`app/core/config.py`): environment-driven settings (`IIS_*`). Relative paths are resolved
  against `backend/`, so the app behaves the same from any working directory.
* **SHA-256 utility** (`app/core/hashing.py`): bytes/stream/file hashing in 1 MiB chunks, plus a constant-time
  digest comparison. Checked against the FIPS 180-2 test vectors.
* **Storage service** (`app/core/storage.py`)
  * Areas `originals/ versions/ submissions/ reports/ tmp/`, outside any web-served directory.
  * Uploads stream into `tmp/` with the size limit enforced and the SHA-256 computed during the same pass.
  * Random 128-bit internal names; client file names are never used on disk.
  * Exclusive-create writes (`open(..., "xb")`), so an existing file is never overwritten; originals are set
    to `0444`.
  * `resolve()` accepts only `<area>/<32-hex>.<ext>` and rejects absolute paths, `..`, foreign areas and
    symlinks that escape the root.
* **Upload validation** (`app/core/image_validation.py`, `app/core/decode_worker.py`)
  * Magic-byte detection for JPEG, PNG, GIF, WebP, BMP and TIFF. The extension and the declared
    `Content-Type` are recorded but never trusted.
  * Each file is fully decoded in a **separate Python process** (`python -I -B`) with `RLIMIT_AS`,
    `RLIMIT_CPU`, `RLIMIT_FSIZE=0`, a wall-clock timeout, Pillow's decompression-bomb limit raised as an
    error, and Pillow restricted to the same format allow-list (so it can never reach plugins such as EPS,
    which would invoke Ghostscript).
  * The signature format and the decoded format must agree. SVG and every format without a recognised
    signature are rejected.
* **Database** (`app/database/`, `app/models/`): SQLite with `foreign_keys=ON` and WAL. The **complete schema**
  from the specification is created now: `images`, `trusted_references`, `image_versions`,
  `attack_experiments`, `verification_records`, `audit_logs`. It has foreign keys, unique constraints
  (`images.sha256`, one reference per image), check constraints (hash length, enum values, dimensions) and
  indexes. Image bytes are never stored in SQLite; paths are stored relative to the storage root.
* **Ed25519 signing** (`app/defensive/signing.py`, `app/defensive/reference.py`)
  * The key is generated on first start (`0600`, exclusive-create), can be passphrase-encrypted, and is never
    exposed. The public key is published at `GET /api/keys/public`.
  * The canonical reference record is deterministic JSON (sorted keys, compact, ASCII). The exact signed
    string is stored alongside its base64 signature and key ID.
* **Image registration** (`app/services/registration.py`), following §7.1 of the specification: validate,
  detect the real format, hash, create the ID, store the original read-only, re-hash the stored copy, sign the
  canonical record, and commit image + reference + audit entry in **one transaction**. If anything fails, the
  stored file is removed, and rejected uploads are audit-logged. Duplicate content returns `409` with the
  existing image ID.
* **HTTP layer** (`app/api/`, `app/main.py`)
  * Endpoints: `GET /api/health`, `GET /api/keys/public`, `POST /api/images/register`, `GET /api/images`,
    `GET /api/images/{id}`, `GET /api/images/{id}/versions`, `GET /api/images/{id}/content`. All are documented
    in OpenAPI at `/docs`.
  * Pure-ASGI body-size limit that checks both the declared `Content-Length` and the streamed byte count,
    security headers (nosniff, frame-deny, CSP on API responses), and CORS limited to the dev frontend.
  * Optional bearer token (`IIS_API_TOKEN`) on mutating endpoints.
  * One error envelope for all errors; unexpected errors return a generic 500 with no internal details.

### Frontend (React 19, TypeScript, Vite 8, Tailwind 4, Lucide)

* Layout with sidebar navigation and a live backend status indicator (online state, auth mode, signing key ID).
* **Register Image** page: drag-and-drop or browse, local preview, file details, and a **browser-side
  SHA-256** (Web Crypto) that is compared with the server's hash to show the server received exactly the
  selected bytes. It shows the registration confirmation (detected format, extension check, dimensions,
  size, key ID) and the signed canonical record with its signature. It handles duplicate, unsupported-format
  and invalid-file errors, with a link to the existing image for duplicates.
* **Registered Images** list and **Image detail** page: the preview is served through the API, with file
  details, the trusted reference (canonical record and signature) and the versions table, which stays empty
  until Milestone 2.
* Typed API client with error-envelope parsing and optional bearer token.
* Only implemented pages appear in the navigation. There are no placeholder screens.

## 2. Files created

```
.gitignore  .env.example  README.md
docs/IMPLEMENTATION_PLAN.md  docs/KEY_MANAGEMENT.md  docs/milestones/milestone-1.md
scripts/setup.sh  scripts/run_backend.sh  scripts/run_frontend.sh  scripts/test.sh

backend/pyproject.toml  backend/requirements.txt  backend/requirements-dev.txt
backend/app/main.py
backend/app/api/{deps,images,system}.py
backend/app/core/{config,errors,hashing,storage,filenames,image_validation,decode_worker,middleware}.py
backend/app/database/session.py
backend/app/models/{_common,image,experiment,verification,audit}.py
backend/app/schemas/image.py
backend/app/defensive/{signing,reference}.py
backend/app/services/{audit,registration}.py
backend/tests/{conftest,test_hashing,test_storage,test_image_validation,test_signing,
               test_registration_api,test_http_security}.py

frontend/{package.json,package-lock.json,index.html,vite.config.ts,tsconfig.json,tsconfig.node.json}
frontend/public/favicon.svg
frontend/src/{main.tsx,App.tsx,index.css}
frontend/src/components/{Layout,ui}.tsx
frontend/src/pages/{RegisterPage,ImagesPage,ImageDetailPage,NotFoundPage}.tsx
frontend/src/services/api.ts  frontend/src/services/api.test.ts
frontend/src/hooks/useAsync.ts  frontend/src/types/api.ts
frontend/src/lib/{format,hash}.ts  frontend/src/lib/{format,hash}.test.ts
```

## 3. Test results (actual output, `./scripts/test.sh`)

**Backend: 71 passed, 0 failed** (pytest 9.2, Python 3.12, about 3.6 s)

| Module | Tests | Covers |
|---|---|---|
| `test_hashing.py` | 4 | FIPS vectors, stream/file equivalence across chunk boundaries, 1-bit change → new digest |
| `test_storage.py` | 17 | areas, streaming limit + cleanup, random names, read-only originals, **no overwrite on forced collision**, traversal (8 payloads), symlink escape, delete outside root |
| `test_image_validation.py` | 20 | 6 formats decode; extension spoofing; SVG/EPS/EXE/empty/text rejected; truncated file; CRC corruption; magic-only garbage; **decompression bomb**; signature/decoder mismatch; timeout; **memory limit actually enforced** |
| `test_signing.py` | 9 | key generation `0600`, persistence, passphrase (right/wrong/missing), fail-closed without auto-generation, no leakage via `repr`, canonical determinism, tampered record and signature detected, foreign key rejected |
| `test_registration_api.py` | 13 | end-to-end registration (hash = hashlib, stored bytes identical, DB rows, audit, signature verifies with the *published* public key), JPEG+EXIF, untrusted extension, 409 duplicate, 415 SVG with nothing stored, 422 corrupt, 413 oversize, filename sanitisation (traversal + RTL override), list/get/versions/content, 404/422 IDs, **no internal paths or key material in any response**, original unchanged after reads |
| `test_http_security.py` | 8 | security headers, CORS allow-list, 413 by Content-Length and by **chunked stream**, bearer-token enforcement, full schema present with FK pragma on, FK and CHECK constraints enforced, generic 500 |

One warning is emitted by a third-party library: Starlette deprecates using `httpx` with its `TestClient`.
It does not affect results.

**Frontend:** `tsc` type-check clean (app and node configs); **vitest 10 passed** (format helpers, Web Crypto
SHA-256 vectors, API error parsing, token header, network-error mapping, ID encoding); production build OK
(284 kB JS, 90 kB gzipped).

**Manual end-to-end checks (performed, not automated):**

* Ran the real server with uvicorn and registered a PNG with curl. The server SHA-256 equalled `sha256sum` of
  the file; the key file was `0600` in a `0700` directory; the stored original was `0444`; `/docs` and
  `/openapi.json` returned 200.
* Drove the full stack in headless Chromium with Playwright. Registering a JPEG showed "Trusted reference
  created and signed" and "Identical" for the local and server hashes. Re-submitting it showed the
  `duplicate_image` error; an SVG showed `unsupported_format`. The list and detail pages rendered with the image
  served through the API. The only browser console errors were the expected 409/415 responses.

## 4. Outstanding issues and known limitations

1. **No migrations (decision D13).** The schema is created with `create_all`. If a later milestone changes a
   table, delete `backend/data/image_integrity.db` (and `backend/storage/`) in development.
2. **Decoder limits are POSIX-only.** On Windows the memory and CPU rlimits do not apply; the timeout and the
   pixel limit still do. Only Linux was tested.
3. **Multi-frame images:** the isolated decoder fully decodes the **first** frame of animated GIF/WebP or
   multi-page TIFF. Later frames are structurally parsed but not fully decoded.
4. **Oversized uploads are not audit-logged.** Only format and decode rejections are; size rejections happen
   in middleware before any service code runs.
5. **No UI for the API token.** The client sends `localStorage["iis.apiToken"]` if present. A settings page is
   planned for Milestone 4.
6. **The image list loads full originals as thumbnails.** This is acceptable for a lab-sized dataset;
   server-side thumbnails would be needed at scale.
7. **Third-party deprecation warning** (Starlette/httpx TestClient), noted above.
8. **Docker test runner** is planned for Milestone 5 and not yet provided.
9. **Signature verification on read** (detecting a tampered reference) is implemented as a primitive and unit
   tested, but the verification endpoint and the REFERENCE_UNTRUSTED classification belong to Milestone 3.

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

```bash
./scripts/test.sh
```

Then open http://127.0.0.1:5173 for the app, or http://127.0.0.1:8000/docs for the API.
