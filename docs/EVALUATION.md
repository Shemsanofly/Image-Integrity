# Evaluation Methodology and Results

This chapter describes how the system was evaluated, defines every metric, and summarises the measured
results. The complete generated results are in [`evaluation/results/report.md`](evaluation/results/report.md),
with raw data in `metrics.json`, `attacks.csv`, `verifications.csv` and `reference_tampering.csv` in the same
directory. **No number in this chapter was entered by hand.** The summary tables are copied from the
generated report of the run identified in §6.

## 1. Research questions addressed

1. Does the defensive module flag every submitted file whose bytes differ from the registered original, and
   only those (detection rate, false-positive and false-negative rates)?
2. Does it assign the correct class (AUTHENTIC, MODIFIED, UNKNOWN, REFERENCE_UNTRUSTED, INVALID_FILE)?
3. How does the outcome depend on whether the expected original is known (explicit reference, automatic
   lookup inside the lab, automatic lookup outside the lab)?
4. Does signature verification detect tampering with trusted reference records by an attacker who has
   database access but not the private key?
5. How reliably does the offensive module execute its attacks, and does it refuse inapplicable ones?
6. How long do verification and SHA-256 hashing take?

## 2. Dataset

* **Images:** 36 images generated procedurally from a fixed seed (`evaluation/dataset.py`): 24 *registered*
  and 12 *held out* (never registered). Formats cycle through JPEG, PNG, WebP, TIFF, GIF and BMP, sizes range
  from 256×256 to 2048×1536, and the content types are landscape-like scenes, textures, synthetic shapes,
  fractals and document scans. JPEG, PNG, WebP and TIFF images carry EXIF metadata (artist, description,
  software, timestamp).
* **Why generated:** reproducible from a seed, and free of any question of permission to use third-party
  photographs (§6 of the specification). A directory of the user's own images can be evaluated instead:
  `python -m evaluation --images-dir <dir>`.
* **Attack battery** (`evaluation/battery.py`): 28 variants covering all 20 operations of the six categories,
  applied to every registered image. Applicability is decided in advance (for example, JPEG recompression only
  applies to JPEG, and metadata editing not to GIF/BMP); inapplicable combinations are still attempted, to
  measure correct refusal.

## 3. Labelled samples and ground truth

Ground truth is decided **by the evaluation harness, never by the system under test**:

* **tampered** ⇔ the submitted bytes differ from the bytes of the registered original they claim to be;
* **decodable** ⇔ Pillow, restricted to the same six formats, can open, verify and fully load the file in the
  harness process.

| Sample kind | How it is made | Ground truth |
|---|---|---|
| Attack output | every output produced by the battery | tampered iff bytes differ |
| Unchanged copy | the original's exact bytes, submitted under its own name and as `upload.bin` with a generic content type | not tampered |
| Lossless re-encode | PNG/TIFF/BMP/GIF re-saved outside the lab: pixel-identical, byte-different | tampered (bytes differ) |
| Unregistered image | held-out image | tampered relative to the image it is claimed to be (mode A) |

Expected class per mode:

| Sample | Mode A (explicit reference) | Mode B (automatic, in lab) | Mode C (automatic, outside lab) |
|---|---|---|---|
| not tampered | AUTHENTIC | AUTHENTIC | AUTHENTIC |
| tampered, not decodable | INVALID_FILE | INVALID_FILE | INVALID_FILE |
| tampered, decodable, bytes equal another registered image (replacement) | MODIFIED | AUTHENTIC (as that image) | AUTHENTIC (as that image) |
| tampered, decodable attack output | MODIFIED | MODIFIED (linked via lab record) | UNKNOWN |
| lossless re-encode | MODIFIED | UNKNOWN | UNKNOWN |
| unregistered image | MODIFIED | UNKNOWN | UNKNOWN |

Mode C uses a **second, fresh instance** in which only the originals are registered (with a different signing
key). It shows what automatic lookup does for files modified elsewhere, where no lab record exists.

## 4. Metric definitions

Implemented in `evaluation/metrics.py` and unit-tested.

| Metric | Definition |
|---|---|
| Flagged | the classification is anything other than AUTHENTIC |
| Detection rate (TPR) | flagged tampered samples / tampered samples |
| False-negative rate | tampered samples classified AUTHENTIC / tampered samples |
| False-positive rate | flagged untampered samples / untampered samples |
| Classification accuracy | samples whose class equals the expected class / samples |
| Attack execution success rate | applicable attempts with status SUCCESS or CORRUPTED_OUTPUT / applicable attempts |
| Inapplicable refusal rate | inapplicable attempts recorded FAILED / inapplicable attempts |
| Reference-tamper detection | tampered references reported untrusted / tampered references |
| Verification processing time | server-measured time per verification (`processing_time_ms`), plus client round trip |
| Hash computation time | server-measured SHA-256 time inside verification (`timing.hash_ms`), plus a stand-alone benchmark |

Every rate is reported with its count and a **95 % Wilson score interval**. An observed 100 % on n samples
supports only the claim that the true rate is at least the interval's lower bound.

Replacement outputs are excluded from the detection rates of modes B and C. With no expected image stated,
bytes that *are* another registered image are correctly AUTHENTIC as that image; their outcomes are reported
separately.

## 5. Validity checks of the harness itself

* **The harness can fail.** I ran the evaluation against a deliberately weakened system: the hash comparison
  looked only at the first hex character, and reference verification always reported "trusted". The harness
  reported a mode-A detection rate of 92.45 % (8 tampered files accepted as AUTHENTIC) and 0 of 4 tampered
  references detected. The code was then restored.
* **Independent ground truth:** tampered/untampered comes from byte comparison and decodability from a
  separate decode in the harness; neither uses the system's answer.
* **Fingerprint cross-check:** every registration response's SHA-256 is compared with the harness's own
  SHA-256, and every downloaded attack output is compared with its recorded modified SHA-256.

## 6. Results summary

See [`evaluation/results/report.md`](evaluation/results/report.md) for all tables, including confusion
matrices, per-attack evidence, per-category execution statistics, perceptual-hint accuracy and timing by
file size.

RESULTS_PLACEHOLDER

## 7. Reproducing

```bash
cd backend && .venv/bin/python -m evaluation --out ../docs/evaluation/results
```

Options: `--seed`, `--registered`, `--unregistered`, `--images-dir <your images>`, `--quick` (tiny smoke
run), `--no-outside-lab`. With the same seed, the dataset, attacks and classifications are identical; the
timings will differ between machines and runs.
