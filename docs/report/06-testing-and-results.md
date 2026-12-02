# 6. Testing and Experimental Results

## 6.1 Testing methodology

### 6.1.1 Test levels

| Level | Tool | What it covers |
|---|---|---|
| Unit | pytest, Vitest | Hashing, storage rules, validation, signing, attack operations, containers, classification, reference verification, comparison, metrics; frontend helpers and the schema-to-form logic |
| API | pytest with FastAPI `TestClient` | Every endpoint through HTTP: status codes, records, files, audit events, security headers, tokens, leak checks |
| Workflow | pytest (`test_integration_workflow.py`) | The 11-step integration workflow from the brief, through the HTTP API |
| User interface | Playwright (Chromium) | The 14 acceptance criteria, driven through the separate attacker and defender workspaces; a second test runs against a server with role tokens and checks the enforced separation |
| Container | Docker | The backend suite as an unprivileged user, with a read-only filesystem and no network |
| Controlled evaluation | `python -m evaluation` | Labelled dataset, three verification modes, reference tampering, timing (§6.3) |

### 6.1.2 Test inventory

| Suite | File | Cases |
|---|---|---|
| Backend | `test_offensive_engine.py` | 49 |
| | `test_defensive_core.py` | 30 |
| | `test_attacks_api.py` | 26 |
| | `test_verification_api.py` | 23 |
| | `test_image_validation.py` | 20 |
| | `test_storage.py` | 17 |
| | `test_registration_api.py` | 13 |
| | `test_signing.py` | 9 |
| | `test_reports_api.py` | 9 |
| | `test_http_security.py` | 8 |
| | `test_evaluation.py` | 8 |
| | `test_roles.py` | 16 |
| | `test_hashing.py` | 4 |
| | `test_integration_workflow.py` | 1 |
| | **Backend total** | **233** (181 test functions, some parametrised) |
| Frontend | `schemaForm.test.ts` 8, `api.test.ts` 5, `format.test.ts` 4, `workspaces.test.ts` 4, `hash.test.ts` 1 | **22** |
| UI (Playwright) | `e2e/acceptance.spec.ts` (criteria 1–14, local-lab mode), `e2e/roles.spec.ts` (enforced roles) | **2** |

Final state: all 233 backend tests pass, all 22 frontend tests pass, the TypeScript type-check is clean, the
production build succeeds without warnings, and both browser tests pass. The Docker run (§6.1.1) was done
before the role separation, with 217 tests.

### 6.1.3 Checking that the tests can fail

A passing test suite only means something if it would fail when the code is wrong. Each key safeguard was
therefore disabled once, on purpose, and the relevant tests were run:

| Safeguard disabled | Effect observed |
|---|---|
| Re-hashing the original before an attack | tamper-detection test failed |
| Attack service writing into the original (injected) | original-preservation test failed |
| Ed25519 signature check | 2 tests failed |
| DB ↔ signed-record consistency check | 3 tests failed |
| "Unregistered is UNKNOWN" rule (changed to MODIFIED) | 5 tests failed |
| Signature check, during the UI acceptance test | failed at criterion 14 |
| Server role check (every role admitted) | 3 role tests failed |
| UI workspace guard (every workspace unlocked) | enforced-roles browser test failed |
| Hash comparison reduced to one hex character, and references always trusted (evaluation harness) | evaluation reported 92.45 % detection and 0/4 tampered references detected |

Each defect was reverted afterwards, and the suites passed again.

## 6.2 Acceptance demonstration

The brief's 14 acceptance criteria are covered at two levels: through the API (`test_integration_workflow.py`)
and through the browser (`e2e/acceptance.spec.ts`). In the browser test, the defender registers the image in
the defender workspace and the attacker attacks it in the attacker workspace. The attacker downloads the
tampered file and the defender uploads it. The test verifies it twice: once using lab records (MODIFIED), and
once as a real recipient (UNKNOWN, then MODIFIED after the expected image is chosen from the similarity hint).

| # | Criterion | Shown by |
|---|---|---|
| 1–2 | Upload an original; SHA-256 registered and reference signed | Figure 5.2 |
| 3–6 | Open the lab; controlled pixel modification; separate modified image; experiment recorded | Figure 5.1 |
| 7–10 | Submit the modified image; reference identified; mismatch detected; MODIFIED with evidence | Figure 5.3 |
| 11 | Original unchanged | SHA-256 of the stored original equals the fixture's (UI test); byte comparison after all 28 attack variants (§6.4.4) |
| 12 | Unchanged copy is AUTHENTIC | Figure 6.1 |
| 13 | Unregistered image is UNKNOWN | Figure 6.2 |
| 14 | Tampered reference fails signature verification | Figures 5.5 and 6.3 |

![Figure 6.1 – AUTHENTIC](figures/fig-05-verification-authentic.png)

*Figure 6.1 – An unchanged copy is AUTHENTIC, with the note that this does not mean safe or truthful.*

![Figure 6.2 – UNKNOWN](figures/fig-06-verification-unknown.png)

*Figure 6.2 – An unregistered image is UNKNOWN, not MODIFIED.*

![Figure 6.3 – REFERENCE_UNTRUSTED](figures/fig-10-verification-reference-untrusted.png)

*Figure 6.3 – After the reference record is altered in the database, the same unchanged copy is
REFERENCE_UNTRUSTED.*

## 6.3 Experimental method

The method is detailed in `docs/EVALUATION.md`; this section summarises it.

* **Dataset.** 36 procedurally generated images from seed 20261202: 24 registered and 12 held out. Formats:
  JPEG 12, PNG 9, WebP 6, TIFF 3, GIF 3, BMP 3. Sizes up to 3.15 MP. EXIF metadata wherever the format
  supports it. Generated images avoid any question of permission to use third-party photographs.
* **Attack battery.** 28 variants covering all 20 operations, applied to all 24 registered images (672
  attempts). Applicability was decided in advance.
* **Ground truth** is decided by the harness: *tampered* means the bytes differ from the claimed original;
  *decodable* is judged by a separate decode in the harness. The system's own answers are never used as
  labels.
* **Samples per mode (666):** 598 attack outputs, 48 unchanged copies (exact copies and renamed copies with a
  generic content type), 8 lossless re-encodes (pixel-identical, byte-different) and 12 unregistered images.
* **Three modes:**
  * **A:** the expected original is supplied.
  * **B:** automatic lookup inside the lab, where lab records can link outputs to originals.
  * **C:** automatic lookup on a fresh instance where only the originals are registered, simulating files
    modified elsewhere.
* **Reference tampering.** Six scenarios were applied directly to the database by an "attacker" without the
  private key. The 18 untampered references served as controls.
* **Metrics.** Detection rate, false-negative rate, false-positive rate, classification accuracy, attack
  execution success rate, refusal rate for inapplicable attacks, and timings. Every rate is reported with a
  95 % Wilson interval.
* **Run.** 2026-12-02, commit `8f1f71e`, Intel Xeon @ 2.10 GHz (4 cores), Python 3.12.3, Pillow 13.0.0,
  ExifTool 12.76, in-process HTTP client. Run time 393.7 s.

All numbers below are copied from the generated report, `docs/evaluation/results/report.md`. The headline
figures were re-derived from the raw CSV files with independent code and matched.

## 6.4 Results

### 6.4.1 Detection (RQ1)

| Mode | Positives | Negatives | Detection rate | False-negative rate | False-positive rate |
|---|---|---|---|---|---|
| A — expected reference supplied | 618 | 48 | 100.00 % (618/618; 95 % CI 99.38–100.00 %) | 0.00 % (0/618; 95 % CI 0.00–0.62 %) | 0.00 % (0/48; 95 % CI 0.00–7.41 %) |
| B — automatic lookup, in the lab ¹ | 594 | 48 | 100.00 % (594/594; 95 % CI 99.36–100.00 %) | 0.00 % (0/594; 95 % CI 0.00–0.64 %) | 0.00 % (0/48; 95 % CI 0.00–7.41 %) |
| C — automatic lookup, outside the lab ¹ | 594 | 48 | 100.00 % (594/594; 95 % CI 99.36–100.00 %) | 0.00 % (0/594; 95 % CI 0.00–0.64 %) | 0.00 % (0/48; 95 % CI 0.00–7.41 %) |

¹ The 24 replacement outputs are excluded in modes B and C: with no expected image stated, bytes that *are*
another registered image are correctly AUTHENTIC as that image.

No differing file was accepted as authentic and no identical file was rejected. The defensible claim is the
interval, not "perfect detection". With the expected reference supplied, a true false-negative rate above
0.62 % is unlikely (95 % confidence) for files and modifications like these. The false-positive interval is
wide because there were only 48 negatives.

### 6.4.2 Classification and the role of the reference (RQ2, RQ3)

Every sample received its expected class in every mode: 100.00 % (666/666; 95 % CI 99.43–100.00 %) each.
The confusion matrices show what "flagged" means in each mode:

| Expected class | Mode A | Mode B | Mode C |
|---|---|---|---|
| AUTHENTIC | 48 | 72 (48 copies + 24 replacements) | 72 |
| MODIFIED | 547 | 503 | — |
| INVALID_FILE | 71 | 71 | 71 |
| UNKNOWN | — | 20 | 523 |

Without the expected original and without a lab record (mode C), every decodable modified file is UNKNOWN:
a hash cannot say *which* original a changed file came from. Replacements are detected only when the
expected image is named (mode A, MODIFIED 24/24). The 8 lossless re-encodes are MODIFIED in mode A and
UNKNOWN otherwise, although their pixels are identical, because the system verifies files, not pictures.

### 6.4.3 Reference tampering (RQ4)

| Scenario | Submitted | Reference trusted? | Explicit verification |
|---|---|---|---|
| SHA-256 edited inside the signed record | forgery | no | REFERENCE_UNTRUSTED |
| Width edited inside the signed record | original copy | no | REFERENCE_UNTRUSTED |
| Both DB hash columns re-pointed at a forgery | forgery | no | REFERENCE_UNTRUSTED |
| One signature bit flipped | original copy | no | REFERENCE_UNTRUSTED |
| Record re-signed with the attacker's own key | forgery | no | REFERENCE_UNTRUSTED |
| Reference row deleted | original copy | no | REFERENCE_UNTRUSTED |
| Untampered controls | — | 18/18 trusted | — |

All 6 scenarios were detected (95 % CI 60.97–100.00 %; six scenarios demonstrate the mechanisms but are
too few to estimate a rate). The "DB hash columns re-pointed" scenario shows why the decision uses the
fingerprint inside the signed record. The signature there is still valid, and the attack is caught only
because the database columns no longer agree with the signed record. A system that trusted its database
columns would have reported the forgery as AUTHENTIC.

### 6.4.4 Attack execution and evidence (RQ5)

| Measure | Result |
|---|---|
| Execution success rate (applicable attempts) | 100.00 % (598/598; 95 % CI 99.36–100.00 %) |
| Inapplicable attempts correctly refused | 100.00 % (74/74; 95 % CI 95.07–100.00 %) |
| Executed attacks that changed the SHA-256 | 598/598 |
| Originals byte-identical after every attack | yes (checked by the test suite and the evaluation's fingerprint cross-checks) |

Supplementary evidence (mode A, medians per attack variant) explains *what kind* of change occurred:

| Attack | Median % pixels differing | Median % differing > 8 levels | Median perceptual distance |
|---|---|---|---|
| Single pixel | 0.34 | 0.00 | 0 |
| Rectangle (10 %) | 1.39 | 1.01 | 4 |
| Brightness +5 % | 100.00 | 49.55 | 3 |
| Greyscale | 100.00 | 99.93 | **0** |
| Noise ±3 | 79.80 | 0.00 | 1 |
| Rotate 90° | 96.55 | 86.43 | 28 |
| Metadata edits (60 outputs) | **0.00** | 0.00 | 0 |
| JPEG quality 95 | 23.11 | 0.49 | 0 |
| JPEG quality 50 | 96.48 | 4.03 | 2 |
| Convert to PNG (18 outputs) | **0.00** | 0.00 | 0 |

Three observations matter for the argument of this report:

* **Changes invisible in the picture are still detected.** All 60 metadata outputs and all 18 PNG
  conversions were pixel-identical to the original and still MODIFIED.
* **Perceptual hashing has blind spots.** Greyscale conversion leaves the dHash unchanged (distance 0),
  because the hash is computed on luminance.
* **The pixel statistics need context.** A single-pixel edit shows a median of 0.34 % differing pixels
  because re-encoding the 12 JPEG originals spreads the change across neighbouring pixels.

For files modified outside the lab (mode C), the perceptual hint proposed the true original first for
82.41 % of pixel manipulations, but only 36.11 % of geometric transformations. Hints are useful for triage
only.

### 6.4.5 Timing (RQ6)

| Measure | Median | p95 | Max |
|---|---|---|---|
| Verification processing (server, n = 666) | 164.7 ms | 285.6 ms | 419.9 ms |
| SHA-256 inside verification | 0.1 ms | 1.8 ms | 3.9 ms |
| Registration round trip (n = 24) | 86.3 ms | 119.2 ms | 127.9 ms |
| Attack execution (n = 672) | 84.9 ms | 284.6 ms | 781.0 ms |

The SHA-256 benchmark ran at about 1.2 GiB/s (1211, 1215 and 1174 MiB/s for 1, 8 and 32 MiB). Hashing is
therefore well under 1 % of verification time. Most of the time goes to the isolated decoder processes (a
security control) and the supplementary comparison. These figures apply to one machine without network
latency.

## 6.5 Answers to the research questions

| RQ | Answer (from §6.4) |
|---|---|
| RQ1 | Yes, on this dataset: 618/618 modified files flagged and 0/48 identical copies rejected; 95 % intervals 99.38–100 % and 0–7.41 % |
| RQ2 | Yes: 666/666 samples correctly classified in each of the three modes |
| RQ3 | Strongly. With the expected original, modifications are MODIFIED; without it, they are UNKNOWN unless a lab record links them; replacements need the expected image |
| RQ4 | Yes: all six tampering scenarios were detected, each with a specific reason; 18/18 controls trusted |
| RQ5 | 598/598 applicable attacks executed and 74/74 inapplicable attacks refused; originals were never modified |
| RQ6 | Median 164.7 ms per verification; SHA-256 is about 0.1 ms of that, running at about 1.2 GiB/s |
