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

**Run:** 2026-12-02, commit `8f1f71e`, seed 20261202. The dataset had 24 registered and 12 held-out images
(JPEG 12, PNG 9, WebP 6, TIFF 3, GIF 3, BMP 3; median 0.39 MP, max 3.15 MP). Each mode verified 666 labelled
samples. Machine: Intel Xeon @ 2.10 GHz, 4 cores, Python 3.12.3, Pillow 13.0.0, ExifTool 12.76. Run time 393.7 s.

### 6.1 Detection (research questions 1 and 3)

| Mode | Positives | Negatives | Detection rate | False-negative rate | False-positive rate |
|---|---|---|---|---|---|
| A — expected reference supplied | 618 | 48 | 100.00 % (618/618; 95 % CI 99.38–100.00 %) | 0.00 % (0/618; 95 % CI 0.00–0.62 %) | 0.00 % (0/48; 95 % CI 0.00–7.41 %) |
| B — automatic lookup, inside the lab ¹ | 594 | 48 | 100.00 % (594/594; 95 % CI 99.36–100.00 %) | 0.00 % (0/594; 95 % CI 0.00–0.64 %) | 0.00 % (0/48; 95 % CI 0.00–7.41 %) |
| C — automatic lookup, outside the lab ¹ | 594 | 48 | 100.00 % (594/594; 95 % CI 99.36–100.00 %) | 0.00 % (0/594; 95 % CI 0.00–0.64 %) | 0.00 % (0/48; 95 % CI 0.00–7.41 %) |

¹ The 24 replacement outputs are excluded in modes B and C (see §4).

**Interpretation.** In this experiment, no file whose bytes differed from its registered original was
accepted as AUTHENTIC, in any mode, and no byte-identical copy was rejected. The defensible statement is the
interval: with the expected reference supplied, the observed false-negative rate is 0 of 618, consistent with
a true rate of at most 0.62 % at 95 % confidence for files and modifications like these. The false-positive
interval is wide (up to 7.41 %) because there were only 48 negatives. The theoretical guarantee comes from
SHA-256 itself; the experiment shows the implementation applies it correctly.

"Detected" means different things in different modes (research question 3). The confusion matrices in the
full report show this:

* **Mode A:** every tampered file was MODIFIED (547) or INVALID_FILE (71).
* **Mode B:** lab records link attack outputs to their originals, so they are MODIFIED (503). The 20 files
  made outside the lab (8 re-encodes and 12 unregistered images) are UNKNOWN.
* **Mode C:** with no lab records, all 523 decodable tampered files are **UNKNOWN**, which is not evidence of
  tampering. The hash alone cannot say which original a modified file came from.
* **Replacements:** the 24 replacements are MODIFIED when the expected image is named (mode A), but
  AUTHENTIC *as the substituted image* without it (modes B and C). Detecting substitution requires knowing
  which image was expected.

### 6.2 Exact classification (research question 2)

Every one of the 666 samples received exactly the expected class in each mode: 100.00 % (666/666;
95 % CI 99.43–100.00 %).

### 6.3 Reference tampering (research question 4)

| Measure | Result |
|---|---|
| Tampered references reported untrusted | 100.00 % (6/6; 95 % CI 60.97–100.00 %) |
| Explicit verification classified REFERENCE_UNTRUSTED | 100.00 % (6/6; 95 % CI 60.97–100.00 %) |
| Untampered control references reported trusted | 18/18 |

The six scenarios were: editing the SHA-256 inside the signed record, editing the width inside it, re-pointing
both database hash columns at a forged file, flipping one signature bit, re-signing a forged record with an
attacker's own key, and deleting the reference row. Each was detected, and the reasons named the specific
failure (signature mismatch, column/record mismatch, untrusted key, or missing record). With only six
scenarios the interval is wide. They demonstrate the mechanisms rather than estimate a rate.

### 6.4 Attack execution (research question 5)

| Measure | Result |
|---|---|
| Execution success rate (applicable attempts) | 100.00 % (598/598; 95 % CI 99.36–100.00 %) |
| Inapplicable attempts correctly refused | 100.00 % (74/74; 95 % CI 95.07–100.00 %) |

All 598 executed attacks changed the file hash. Notable supplementary results (mode A, medians):

* **Metadata edits** (60 outputs) and **conversion to PNG** (18 outputs) were pixel-identical to the original
  yet MODIFIED: the hash detects byte changes that are invisible in the picture.
* **JPEG recompression:** at quality 95, a median 23.11 % of pixels changed, but only 0.49 % by more than 8
  levels, with perceptual distance 0. The image looks the same, but the file is a different file.
* **Greyscale conversion** has perceptual distance 0: the dHash works on luminance, so this visually obvious
  change is invisible to it. This is a concrete example of why perceptual hashes cannot establish integrity.
* **Binary corruption:** a single flipped bit in the middle left 16 of 24 files decodable (MODIFIED) and 8
  undecodable (INVALID_FILE); 32 corrupted bytes left 9 decodable.
* **Perceptual hints outside the lab** (mode C) proposed the true original first for 82.41 % of
  pixel-manipulated files, but only 36.11 % of geometric transformations, 52.00 % of decodable binary-corrupted
  files, 98.28 % of compressed files and 100 % of metadata edits. These hints are useful for triage, not for
  integrity decisions.

### 6.5 Timing (research question 6)

| Measure | n | Mean | Median | p95 | Max |
|---|---|---|---|---|---|
| Verification processing time (server) | 666 | 168.3 ms | 164.7 ms | 285.6 ms | 419.9 ms |
| SHA-256 computation (inside verification) | 666 | 0.3 ms | 0.1 ms | 1.8 ms | 3.9 ms |
| Registration round trip (client) | 24 | 86.8 ms | 86.3 ms | 119.2 ms | 127.9 ms |
| Attack execution | 672 | 105.1 ms | 84.9 ms | 284.6 ms | 781.0 ms |

The SHA-256 micro-benchmark measured 1211 MiB/s (1 MiB), 1215 MiB/s (8 MiB) and 1174 MiB/s (32 MiB), and
in-pipeline throughput for files ≥ 1 MB had a median of 1250 MB/s. **Hashing accounts for well under 1 % of
verification time.** Most of the time is spent in the isolated, resource-limited decoder processes (a
security control) and the supplementary comparison. These figures are for one machine with an in-process
client. The attack-duration median per category in the full report includes refused attempts, which take
only milliseconds; this is why compression shows a 2.5 ms median.

### 6.6 Threats to validity

* **Synthetic images:** the dataset is procedurally generated rather than camera photographs. The SHA-256
  results do not depend on content, but the supplementary statistics and perceptual-hint accuracy may differ
  on real photographs. Run `--images-dir` with real images to check.
* **Few negatives:** negatives are byte-identical copies (48), so the false-positive estimate is wide.
  Because they are byte-identical by construction, they test that nothing other than the bytes affects the
  verdict; they do not test robustness to real-world noise.
* **Limited modifications:** the modification set is the lab's own battery. Other tools (e.g. a photo editor
  re-saving a file) produce byte changes of the same kind, but were not tested separately.
* **Timings:** measured on one machine without network latency.

## 7. Reproducing

```bash
cd backend && .venv/bin/python -m evaluation --out ../docs/evaluation/results
```

Options: `--seed`, `--registered`, `--unregistered`, `--images-dir <your images>`, `--quick` (tiny smoke
run), `--no-outside-lab`. With the same seed, the dataset, attacks and classifications are identical; the
timings will differ between machines and runs.
