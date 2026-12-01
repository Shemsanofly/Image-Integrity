# Defensive Engine — Verification, Classification and Evidence

## Pipeline (`POST /api/integrity/verify`)

| Step | What happens | Where |
|---|---|---|
| 1 | Upload is streamed to `storage/tmp` with the size limit enforced (oversize → HTTP 413, not recorded) | `core/storage.py` |
| 2 | SHA-256 computed (and timed separately for evaluation) | `core/hashing.py` |
| 3 | Validation: magic-byte allow-list + full decode in the isolated, resource-limited worker. The worker also returns a perceptual hash and a metadata summary, so untrusted parsing stays sandboxed | `core/image_validation.py`, `core/decode_worker.py` |
| 4 | Read-only copy kept in `storage/submissions` as evidence (also for invalid files) | `services/verification.py` |
| 5 | Reference resolution (below) | `services/verification.py` |
| 6 | Trusted-reference verification: signature, key, canonical form, DB consistency | `defensive/reference_verification.py` |
| 7 | Classification | `defensive/classification.py` |
| 8 | Supplementary evidence: format, size, dimensions, metadata diff, pixel statistics, difference image, perceptual distance, similar registered images | `defensive/comparison.py` |
| 9 | Verification record + audit event in one transaction | `models/verification.py` |

## Reference resolution

| Order | Rule | `details.reference.resolution` |
|---|---|---|
| a | The user selected `reference_image_id` | `explicit` |
| b | A registered image (or its reference row) has exactly the submitted SHA-256 | `registered_sha256_match` |
| c | A version produced by a recorded lab experiment has exactly the submitted SHA-256 → that experiment's original | `lab_version` |
| — | none of the above | (no reference → UNKNOWN) |

Rule (c) exists because this is a laboratory: the system knows which files it produced. A modified image
from outside the lab has no recorded link to its original. To check it, **select the expected reference
explicitly**. This limitation is deliberate and documented: a cryptographic hash cannot recognise "a
modified version of X" on its own.

Perceptual similarity (dHash, Hamming distance ≤ 10 of 64 bits) is **never** used to resolve a reference.
For UNKNOWN results, similar registered images are listed as a hint (`similar_registered_images`), with a
note to re-verify with one of them selected.

## Classification (first match wins)

| Classification | Condition |
|---|---|
| `INVALID_FILE` | Submission failed validation (unsupported format such as SVG, corrupted structure, decompression bomb, decoder limits) |
| `UNKNOWN` | No reference resolved. Never reported as MODIFIED |
| `REFERENCE_UNTRUSTED` | Reference found but failed any trust check below |
| `AUTHENTIC` | Submitted SHA-256 equals the SHA-256 **inside the signed record** |
| `MODIFIED` | Submitted SHA-256 differs from the signed SHA-256 |

`signature_status` is `VALID`, `INVALID` or `NOT_CHECKED` (no reference resolved).

For an INVALID_FILE that came from a lab experiment (e.g. a truncated copy), the reference is still
resolved and reported as evidence; the classification remains INVALID_FILE.

## Trusted-reference checks (`POST /api/integrity/verify-reference/{image_id}`, and during every verification)

1. A `trusted_references` row exists.
2. `signing_key_id` is the key the server currently trusts (a record re-signed with another key fails).
3. The Ed25519 signature over the stored canonical record is valid.
4. The stored record is exactly canonical and uses schema `image-integrity/trusted-reference/v1`.
5. The database columns agree with the signed record: `images.id`, `sha256`, `file_size`, `image_format`,
   `mime_type`, `width`, `height`, and `trusted_references.sha256`.

Tests cover each of these tamper cases: editing the record; editing `images.sha256`,
`trusted_references.sha256`, width or format; replacing the signature; re-signing with an attacker's key;
non-canonical spacing; and a deleted reference row.

Separately, `stored_original_intact` reports whether the stored copy of the original still matches its
fingerprint. It does not change trust in the signed record, but if it is false, visual comparison is
skipped because comparing against a damaged copy would be misleading.

## Evidence (`details` of a verification record)

| Key | Content |
|---|---|
| `submitted` | file name, SHA-256, size, validity, detected format/MIME, dimensions, mode, frames, perceptual hash, metadata summary, validation error |
| `reference` | image ID, file name, resolution rule, experiment IDs (lab versions), format, dimensions, size, registration time |
| `signature` | status, reasons for failure, key ID, `stored_original_intact` |
| `hash_comparison` | submitted SHA-256, signed reference SHA-256, match |
| `matches_other_registered_image` | when a reference was selected and the bytes are exactly a *different* registered image (replacement) |
| `comparison` | same format/dimensions, size difference, `metadata_differences` (added/removed/changed), `pixels` (differing count and %, "significant" count and % above 8 levels, mean/max difference, changed bounding box), perceptual distance, difference-image availability |
| `similar_registered_images` | UNKNOWN only: perceptually similar registered images (hint) |
| `notes` | including "evidence is supplementary" and, for AUTHENTIC, "not a safety claim" |
| `timing` | `hash_ms`, `total_ms` |

`GET /api/integrity/records/{id}/difference` renders a PNG on demand: a dimmed greyscale reference with
differing pixels in red (brighter means a larger difference). It is available only when both images decode
and have the same dimensions.

## Why evidence never overrides the hash

* Metadata-only edits: 0 % pixel difference, yet MODIFIED (tested).
* JPEG recompression: perceptually near-identical (small dHash distance), most pixels differ by a few
  levels, yet MODIFIED (tested).
* Rotation/resizing: pixel comparison impossible (different dimensions), yet MODIFIED (tested).

## Known limitations

* SHA-256 detects that bytes differ, not *what* changed or *why*.
* Without an explicit reference, a modified file from outside the lab is UNKNOWN. A substituted file that
  is itself registered is AUTHENTIC *as that other image* (tested). Detecting replacement requires knowing
  which image was expected.
* A valid signature protects the reference record only while the private key is protected. It does not
  prove who took the photo or that the registered image was truthful.
* The perceptual hash is a 64-bit dHash: crude, and easily fooled by crops or rotations. It is a hint only.
* Pixel statistics compare the first frame only, in RGBA.
