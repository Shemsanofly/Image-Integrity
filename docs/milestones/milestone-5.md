# Milestone 5 — Evaluation: Delivery Report

**Dates:** 2026-12-01/02
**Scope (from the plan):** run automated tests, conduct controlled experiments, measure detection
performance, document limitations and results; Docker test runner.

## 1. What was implemented

### Evaluation harness (`backend/evaluation/`)

| Module | Purpose |
|---|---|
| `dataset.py` | Seeded procedural dataset (scenes, textures, shapes, fractals, document scans; all six formats; EXIF where supported), or a directory of the user's own images |
| `battery.py` | 28 attack variants covering all 20 operations, with applicability decided in advance |
| `runner.py` | Drives the real application through its HTTP API: registration, attacks, labelled samples, three verification modes, a second fresh instance for the outside-lab mode, reference tampering through the database, timing, a SHA-256 benchmark; writes CSV/JSON/Markdown |
| `metrics.py` | Detection rate, false-positive and false-negative rates, accuracy, confusion matrices, percentiles, Wilson 95 % intervals |
| `report.py` | Renders `metrics.json` into `report.md`; no hand-entered numbers |

Run it with `python -m evaluation --out <dir>`. The method, metric definitions and results are in
[`docs/EVALUATION.md`](../EVALUATION.md); the full generated output is in
[`docs/evaluation/results/`](../evaluation/results/report.md).

### Docker test runner

`docker/backend-tests.Dockerfile` and `scripts/docker_test.sh` run the backend test suite in a container as an
unprivileged user, with a read-only root filesystem and no network. Behind a TLS-intercepting proxy, its CA
can be supplied as a build secret. It is used only while installing packages and is not stored in the image.

## 2. Results (from the generated report; run of 2026-12-02, commit `8f1f71e`)

| Measure | Result |
|---|---|
| Detection rate, expected reference supplied (mode A) | 100.00 % (618/618; 95 % CI 99.38–100.00 %) |
| False-negative rate, mode A | 0.00 % (0/618; 95 % CI 0.00–0.62 %) |
| False-positive rate, mode A | 0.00 % (0/48; 95 % CI 0.00–7.41 %) |
| Exact classification, each mode | 100.00 % (666/666; 95 % CI 99.43–100.00 %) |
| Tampered references detected | 6/6 scenarios; 18/18 untampered controls trusted |
| Attack execution success (applicable) | 100.00 % (598/598; 95 % CI 99.36–100.00 %) |
| Inapplicable attacks correctly refused | 100.00 % (74/74; 95 % CI 95.07–100.00 %) |
| Verification processing time | median 164.7 ms, p95 285.6 ms |
| SHA-256 time inside verification | median 0.1 ms, max 3.9 ms; benchmark ≈ 1.2 GB/s |

**What these results do and do not show.** No differing file was accepted and no identical file was rejected
on this dataset, but that is not perfect detection in general. The confidence interval is the claim. Two
qualitative results matter as much as the rates:

* Without the expected reference and outside the lab (mode C), all 523 decodable tampered files are
  **UNKNOWN**, not MODIFIED. A hash cannot say which original a modified file came from.
* A replaced file is detected only when the expected image is named. Otherwise it is AUTHENTIC *as the
  substituted image*.

## 3. Problems found and fixed during this milestone

1. **Evaluation crash.** The first full run aborted in the reference-tampering phase: two scenarios pointed
   different images at the same forged fingerprint, which the database's unique constraint correctly
   rejected. The small test runs never reached the fifth scenario. Fixed with a distinct forgery per target,
   plus a regression test that runs all six scenarios (commit `8f1f71e`).
2. **Hidden failure status.** That crash initially looked like success because the shell pipeline reported
   `grep`'s exit status. The rerun used `pipefail`, and the README command has no pipe.
3. **Float comparison in a new test** (an upper bound of 0.9999999999999999 rather than 1). The test was
   wrong, not the formula.

## 4. Validity checks

* **The harness detects a broken system.** Against a deliberately weakened build (the hash comparison used
  only the first hex character, and reference verification always reported trusted), it reported a mode-A
  detection rate of 92.45 % and 0/4 tampered references detected. The code was then restored.
* **Independent ground truth:** labels come from byte comparison and a separate decode in the harness, never
  from the system.
* **Fingerprint cross-checks:** every registration response's SHA-256 is compared with the harness's own,
  and every downloaded attack output with its recorded modified SHA-256.
* **Report fidelity:** the headline numbers were recomputed from the raw CSV files with independent code and
  matched, and every measured number in `EVALUATION.md` was checked to appear in the generated report.

## 5. Files

Created:

```
backend/evaluation/{__init__,__main__,dataset,battery,runner,metrics,report}.py
backend/tests/test_evaluation.py
docker/backend-tests.Dockerfile  .dockerignore  scripts/docker_test.sh
docs/EVALUATION.md  docs/milestones/milestone-5.md
docs/evaluation/results/{report.md,metrics.json,attacks.csv,verifications.csv,reference_tampering.csv}
```

Modified: `README.md`, `docs/IMPLEMENTATION_PLAN.md` (decisions D35–D40).

## 6. Tests

| Suite | Result |
|---|---|
| Backend pytest | **217 passed** (8 new in `test_evaluation.py`: Wilson intervals against reference values, rate and detection definitions, confusion and percentiles, deterministic dataset, battery covers every operation, a small end-to-end evaluation, all six tamper scenarios) |
| Backend pytest in Docker (non-root, read-only, no network) | **216 passed** in a fresh image build. After the regression test was added, rebuilding failed because Docker Hub rate-limited the base-image lookup (HTTP 429). The current code was then run in the existing image (unchanged `requirements.txt`) with the source mounted read-only: **217 passed** |
| Frontend (type-check, vitest 18, build) and UI acceptance test | unchanged in this milestone; last run passed |

## 7. Outstanding issues and limitations

1. **Synthetic dataset:** procedurally generated images, not camera photographs. The SHA-256 results do not
   depend on content; the supplementary statistics may differ on real photos (use `--images-dir`).
2. **Few negatives:** 48 byte-identical copies give a wide false-positive interval (up to 7.41 %).
3. **Six tamper scenarios** demonstrate the mechanisms; they are too few to estimate a rate (CI lower bound
   60.97 %).
4. **Single-machine timings** with an in-process client.
5. While decoding deliberately corrupted TIFFs, libtiff prints messages to stderr (C-level, not Python
   warnings). They are harmless and expected. Pillow's Python warnings from the harness's decodability check
   are suppressed, because that check decodes corrupted files on purpose.
6. The Docker runner was verified in this environment by passing proxy settings at build time; on a machine
   with direct internet access no extra arguments are needed.

## 8. How to run

```bash
cd backend && .venv/bin/python -m evaluation --out ../docs/evaluation/results
```

```bash
./scripts/docker_test.sh
```

```bash
./scripts/test.sh
```
