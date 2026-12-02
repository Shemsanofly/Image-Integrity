# Evaluation results

_Generated 2026-12-02 05:30 UTC by `python -m evaluation`; run time 393.7 s. All figures below are measured in this run; nothing is entered by hand._

## 1. Setup

| Item | Value |
|---|---|
| Dataset | procedural (seeded), seed 20261202: 24 registered + 12 unregistered images |
| Formats | JPEG 12, PNG 9, WEBP 6, TIFF 3, GIF 3, BMP 3 |
| Content types | landscape 8, texture 7, shapes 7, fractal 7, document 7 |
| File size | median 89 KiB, max 2455 KiB |
| Image size | median 0.39 MP, max 3.15 MP |
| Attack battery | 28 attack variants applied to every registered image |
| Labelled samples (per mode) | attack_output 598, unchanged_copy 48, lossless_reencode 8, unregistered 12 |
| Machine | Intel(R) Xeon(R) Processor @ 2.10GHz (4 cores), Linux-6.18.44-fc-v1098-x86_64-with-glibc2.39 |
| Software | Python 3.12.3, Pillow 13.0.0, ExifTool 12.76, commit 8f1f71e |
| Client | FastAPI TestClient (in-process; no network latency) |

## 2. Detection performance

Positive = the submitted bytes differ from the registered original (decided by the harness). Flagged = any classification other than AUTHENTIC. Intervals are 95 % Wilson score intervals.

| Mode | Positives | Negatives | Detection rate | False-negative rate | False-positive rate |
|---|---|---|---|---|---|
| A — expected reference supplied | 618 | 48 | 100.00 % (618/618; 95 % CI 99.38–100.00 %) | 0.00 % (0/618; 95 % CI 0.00–0.62 %) | 0.00 % (0/48; 95 % CI 0.00–7.41 %) |
| B — automatic lookup, inside the lab ¹ | 594 | 48 | 100.00 % (594/594; 95 % CI 99.36–100.00 %) | 0.00 % (0/594; 95 % CI 0.00–0.64 %) | 0.00 % (0/48; 95 % CI 0.00–7.41 %) |
| C — automatic lookup, outside the lab ¹ | 594 | 48 | 100.00 % (594/594; 95 % CI 99.36–100.00 %) | 0.00 % (0/594; 95 % CI 0.00–0.64 %) | 0.00 % (0/48; 95 % CI 0.00–7.41 %) |

¹ Replacement outputs are excluded in modes B and C: without a stated expected image, a file that *is* another registered image is correctly AUTHENTIC as that image (see §4).

## 3. Exact classification

| Mode | Classification matches expected class |
|---|---|
| A — expected reference supplied | 100.00 % (666/666; 95 % CI 99.43–100.00 %) |
| B — automatic lookup, inside the lab | 100.00 % (666/666; 95 % CI 99.43–100.00 %) |
| C — automatic lookup, outside the lab | 100.00 % (666/666; 95 % CI 99.43–100.00 %) |

**Confusion matrix, A — expected reference supplied** (rows: expected, columns: actual)

| expected \ actual | AUTHENTIC | INVALID_FILE | MODIFIED |
|---|---|---|---|
| AUTHENTIC | 48 | 0 | 0 |
| INVALID_FILE | 0 | 71 | 0 |
| MODIFIED | 0 | 0 | 547 |

**Confusion matrix, B — automatic lookup, inside the lab** (rows: expected, columns: actual)

| expected \ actual | AUTHENTIC | INVALID_FILE | MODIFIED | UNKNOWN |
|---|---|---|---|---|
| AUTHENTIC | 72 | 0 | 0 | 0 |
| INVALID_FILE | 0 | 71 | 0 | 0 |
| MODIFIED | 0 | 0 | 503 | 0 |
| UNKNOWN | 0 | 0 | 0 | 20 |

**Confusion matrix, C — automatic lookup, outside the lab** (rows: expected, columns: actual)

| expected \ actual | AUTHENTIC | INVALID_FILE | UNKNOWN |
|---|---|---|---|
| AUTHENTIC | 72 | 0 | 0 |
| INVALID_FILE | 0 | 71 | 0 |
| UNKNOWN | 0 | 0 | 523 |

Every sample received exactly the expected classification in every mode.

## 4. Special cases

| Case | A — expected reference supplied | B — automatic lookup, inside the lab | C — automatic lookup, outside the lab |
|---|---|---|---|
| Replacement outputs | MODIFIED 24 | AUTHENTIC 24 | AUTHENTIC 24 |
| Lossless re-encodes (pixel-identical, byte-different) | MODIFIED 8 | UNKNOWN 8 | UNKNOWN 8 |

## 5. Attack execution

672 attempts: 598 applicable by design, 74 inapplicable by design (e.g. JPEG recompression of a PNG, metadata on BMP/GIF).

| Measure | Result |
|---|---|
| Execution success rate (applicable attempts produced an output) | 100.00 % (598/598; 95 % CI 99.36–100.00 %) |
| Inapplicable attempts correctly refused (recorded FAILED) | 100.00 % (74/74; 95 % CI 95.07–100.00 %) |

| Category | Attempts | Applicable | Statuses | Execution success | Hash changed (executed) | Median duration |
|---|---|---|---|---|---|---|
| pixel | 216 | 216 | SUCCESS 216 | 100.00 % (216/216; 95 % CI 98.25–100.00 %) | 100.00 % (216/216; 95 % CI 98.25–100.00 %) | 107.9 ms |
| transform | 144 | 144 | SUCCESS 144 | 100.00 % (144/144; 95 % CI 97.40–100.00 %) | 100.00 % (144/144; 95 % CI 97.40–100.00 %) | 102.6 ms |
| replace | 24 | 24 | SUCCESS 24 | 100.00 % (24/24; 95 % CI 86.20–100.00 %) | 100.00 % (24/24; 95 % CI 86.20–100.00 %) | 82.8 ms |
| metadata | 72 | 60 | SUCCESS 60, FAILED 12 | 100.00 % (60/60; 95 % CI 93.98–100.00 %) | 100.00 % (60/60; 95 % CI 93.98–100.00 %) | 76.8 ms |
| compression | 120 | 58 | SUCCESS 58, FAILED 62 | 100.00 % (58/58; 95 % CI 93.79–100.00 %) | 100.00 % (58/58; 95 % CI 93.79–100.00 %) | 2.5 ms |
| binary | 96 | 96 | SUCCESS 25, CORRUPTED_OUTPUT 71 | 100.00 % (96/96; 95 % CI 96.15–100.00 %) | 100.00 % (96/96; 95 % CI 96.15–100.00 %) | 75.2 ms |

No unexpected outcomes: every applicable attempt executed and every inapplicable attempt was refused.

## 6. Supplementary evidence per attack (mode A)

Pixel statistics are available only when both files decode and have the same dimensions. Perceptual distance is the dHash Hamming distance out of 64 bits (≤ 10 is treated as visually similar).

| Attack | n | Classifications | Pixel-identical outputs | Median % pixels differing | Median % differing > 8 levels | Median perceptual distance |
|---|---|---|---|---|---|---|
| pixel / single pixel | 24 | MODIFIED 24 | 0 | 0.34 | 0.00 | 0 |
| pixel / rectangle 10% | 24 | MODIFIED 24 | 0 | 1.39 | 1.01 | 4 |
| pixel / circle | 24 | MODIFIED 24 | 0 | 2.28 | 1.78 | 5 |
| pixel / brightness +5% | 24 | MODIFIED 24 | 0 | 100.00 | 49.55 | 3 |
| pixel / brightness +50% | 24 | MODIFIED 24 | 0 | 100.00 | 100.00 | 4 |
| pixel / contrast -20% | 24 | MODIFIED 24 | 0 | 100.00 | 97.72 | 3 |
| pixel / greyscale | 24 | MODIFIED 24 | 0 | 100.00 | 99.93 | 0 |
| pixel / noise ±3 | 24 | MODIFIED 24 | 0 | 79.80 | 0.00 | 1 |
| pixel / salt & pepper 1% | 24 | MODIFIED 24 | 0 | 8.52 | 0.80 | 4 |
| transform / crop 90% | 24 | MODIFIED 24 | 0 | — | — | 10 |
| transform / resize 50% | 24 | MODIFIED 24 | 0 | — | — | 1 |
| transform / rotate 90° | 24 | MODIFIED 24 | 0 | 96.55 | 86.43 | 28 |
| transform / rotate 3° | 24 | MODIFIED 24 | 0 | 81.84 | 17.71 | 15 |
| transform / flip horizontal | 24 | MODIFIED 24 | 0 | 91.58 | 22.02 | 25 |
| transform / flip vertical | 24 | MODIFIED 24 | 0 | 96.43 | 75.22 | 24 |
| replace / replace | 24 | MODIFIED 24 | 0 | — | — | 26 |
| metadata / set artist | 20 | MODIFIED 20 | 20 | 0.00 | 0.00 | 0 |
| metadata / set timestamp | 20 | MODIFIED 20 | 20 | 0.00 | 0.00 | 0 |
| metadata / remove metadata | 20 | MODIFIED 20 | 20 | 0.00 | 0.00 | 0 |
| compression / JPEG q95 | 8 | MODIFIED 8 | 0 | 23.11 | 0.49 | 0 |
| compression / JPEG q75 | 8 | MODIFIED 8 | 0 | 58.26 | 2.18 | 1 |
| compression / JPEG q50 | 8 | MODIFIED 8 | 0 | 96.48 | 4.03 | 2 |
| compression / convert to PNG | 18 | MODIFIED 18 | 18 | 0.00 | 0.00 | 0 |
| binary / bit flip (middle) | 24 | MODIFIED 16, INVALID_FILE 8 | 0 | 31.25 | 0.50 | 1 |
| binary / header byte | 24 | INVALID_FILE 24 | 0 | — | — | — |
| binary / truncate 50% | 24 | INVALID_FILE 24 | 0 | — | — | — |
| binary / corrupt 32 bytes | 24 | MODIFIED 9, INVALID_FILE 15 | 0 | 87.51 | 86.91 | 24 |
| compression / convert to JPEG | 16 | MODIFIED 16 | 0 | 94.09 | 1.37 | 0 |

## 7. Perceptual similarity hints outside the lab (mode C)

For tampered files classified UNKNOWN: how often the hint list proposes the true original. The hint never changes the classification.

| Attack category | True original ranked first | True original listed at all |
|---|---|---|
| pixel | 82.41 % (178/216; 95 % CI 76.78–86.91 %) | 87.50 % (189/216; 95 % CI 82.42–91.27 %) |
| transform | 36.11 % (52/144; 95 % CI 28.72–44.22 %) | 38.89 % (56/144; 95 % CI 31.31–47.04 %) |
| metadata | 100.00 % (60/60; 95 % CI 93.98–100.00 %) | 100.00 % (60/60; 95 % CI 93.98–100.00 %) |
| compression | 98.28 % (57/58; 95 % CI 90.86–99.69 %) | 98.28 % (57/58; 95 % CI 90.86–99.69 %) |
| binary | 52.00 % (13/25; 95 % CI 33.50–69.97 %) | 56.00 % (14/25; 95 % CI 37.07–73.33 %) |

## 8. Trusted-reference tampering (attacker with database access, without the private key)

| Measure | Result |
|---|---|
| Tampered references reported untrusted by verify-reference | 100.00 % (6/6; 95 % CI 60.97–100.00 %) |
| Explicit verification of the submitted file classified REFERENCE_UNTRUSTED | 100.00 % (6/6; 95 % CI 60.97–100.00 %) |

| Tampering | Submitted | Reference trusted? | Explicit verification | Automatic verification | Reasons reported |
|---|---|---|---|---|---|
| record_sha256_edited | forgery | False | REFERENCE_UNTRUSTED | UNKNOWN | Ed25519 signature does not match the stored canonical record. | Database column images.sha256 does not match the signed record. | Database column trusted_references.sha256 does not match the signed record. |
| record_width_edited | original copy | False | REFERENCE_UNTRUSTED | REFERENCE_UNTRUSTED | Ed25519 signature does not match the stored canonical record. | Database column images.width does not match the signed record. |
| db_columns_rehashed_to_forgery | forgery | False | REFERENCE_UNTRUSTED | REFERENCE_UNTRUSTED | Database column images.sha256 does not match the signed record. | Database column trusted_references.sha256 does not match the signed record. |
| signature_bit_flipped | original copy | False | REFERENCE_UNTRUSTED | REFERENCE_UNTRUSTED | Ed25519 signature does not match the stored canonical record. |
| resigned_with_attacker_key | forgery | False | REFERENCE_UNTRUSTED | REFERENCE_UNTRUSTED | Reference was signed by key 16e95b5c1edcef79, not by the currently trusted key d82a7dd0ad1a171b. | Ed25519 signature does not match the stored canonical record. |
| reference_row_deleted | original copy | False | REFERENCE_UNTRUSTED | REFERENCE_UNTRUSTED | No trusted reference record exists for this image. |
| none |  | 18/18 trusted |  |  |  |

## 9. Timing

Times are measured on the machine above with an in-process client (no network). They are indicative for this machine only.

| Measure | n | Mean | Median | p95 | Max |
|---|---|---|---|---|---|
| Verification processing time (server) | 666 | 168.3 ms | 164.7 ms | 285.6 ms | 419.9 ms |
| Verification round trip (client) | 666 | 176.0 ms | 172.3 ms | 293.6 ms | 430.5 ms |
| SHA-256 computation (inside verification) | 666 | 0.3 ms | 0.1 ms | 1.8 ms | 3.9 ms |
| Registration round trip (client) | 24 | 86.8 ms | 86.3 ms | 119.2 ms | 127.9 ms |
| Attack execution | 672 | 105.1 ms | 84.9 ms | 284.6 ms | 781.0 ms |

**By submitted file size**

| File size | n | Median processing | p95 processing | Median SHA-256 |
|---|---|---|---|---|
| < 100 KB | 354 | 141.3 ms | 266.1 ms | 0.041 ms |
| 100 KB – 1 MB | 220 | 185.2 ms | 303.5 ms | 0.174 ms |
| 1 – 5 MB | 92 | 196.1 ms | 262.3 ms | 1.469 ms |

In-pipeline SHA-256 throughput for files ≥ 1 MB: median 1250 MB/s (n = 92).

**SHA-256 micro-benchmark** (random data in a file, median of 5 runs)

| Size | Median time | Throughput |
|---|---|---|
| 1 MiB | 0.83 ms | 1211 MiB/s |
| 8 MiB | 6.58 ms | 1215 MiB/s |
| 32 MiB | 27.27 ms | 1174 MiB/s |

SHA-256 is a small part of verification time; most time is spent in the isolated decoder processes and the supplementary comparison.

## 10. Interpretation and threats to validity

* An observed detection rate of 100 % on this dataset does not show that detection is perfect in general. The lower bound of the confidence interval is the defensible statement. The theoretical basis is SHA-256's second-preimage resistance; this experiment shows that the implementation applies it correctly to these cases.
* Byte-identical negatives are, by construction, easy for a hash. The false-positive measurement checks that nothing other than the bytes (file name, declared type, time, repetition) influences the verdict.
* Pixel-identical re-encodes are classified MODIFIED/UNKNOWN by design: the system verifies files, not pictures.
* Mode B links modified files to originals through lab records; that link does not exist for files modified elsewhere (mode C). Mode A is the realistic deployment setting.
* The dataset is procedurally generated, not camera photographs; supplementary statistics may differ on real photos.
* Timings come from one machine and an in-process client; absolute values will differ elsewhere.

