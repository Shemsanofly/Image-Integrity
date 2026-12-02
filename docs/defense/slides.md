---
marp: true
theme: default
paginate: true
size: 16:9
style: |
  section { font-size: 28px; color: #0f172a; }
  h1 { color: #0f766e; font-size: 44px; }
  h2 { color: #0f766e; }
  table { font-size: 22px; }
  .small { font-size: 18px; color: #475569; }
  .center { text-align: center; }
  section.tight { font-size: 24px; }
  section.tight table { font-size: 20px; }
---

<!-- _paginate: false -->

# Image Integrity
## An Offensive and Defensive Security System

Registering trusted image references, simulating tampering, and detecting it with SHA-256 and Ed25519

<span class="small">Project defence · source: github.com/Shemsanofly/Image-Integrity</span>

---

# The problem

- Images move through e-mail, cloud storage, CMSs and pipelines, and each step can change them
- Changes can be invisible: recompression, metadata edits, format conversion
- Basic file-sharing offers **no trusted reference** to check a received file against

**Research problem:** how can an organisation establish a trusted reference for an image, simulate unauthorised modifications, and reliably detect and report changes?

---

# Objectives and scope

| In scope (implemented) | Out of scope |
|---|---|
| Signed SHA-256 references for 6 formats | Malware or steganography detection |
| 20 controlled attacks on copies | Forensics on unregistered images |
| 5-class verification with evidence | Proving who took a photo, or that it is truthful |
| Separate attacker / defender workspaces, server-enforced roles | Internet deployment with individual accounts |
| Reports, audit log, web UI | |
| Reproducible evaluation | |

**AUTHENTIC = byte-for-byte identical to a registered file whose signed reference is valid. Nothing more.**

---

# Architecture

![w:1100](../report/diagrams/architecture.png)

---

<!-- _class: tight -->

# Separate attacker and defender

| | Attacker (red team) | Defender (blue team) |
|---|---|---|
| Can | pick targets, attack copies, download the tampered file | register, verify, check signatures, reports |
| Cannot | register, verify, see verifications | run attacks, see attack versions or lab records |

- **Realistic hand-over:** attacker downloads, defender uploads → UNKNOWN until the expected image is named
- **Server-enforced** by role tokens: 401 without a token, 403 for the wrong role (whole matrix tested)
- No tokens (local lab): separated in the UI only, and the UI says so

---

# Offensive module: 20 operations, 6 categories

| Category | Operations |
|---|---|
| Pixel | pixels, rectangle, circle, brightness, contrast, saturation, noise |
| Geometric | crop, resize, rotate, flips |
| Replacement | substitute another registered image |
| Metadata | EXIF fields, timestamps, removal (**lossless** for JPEG/PNG) |
| Compression | JPEG quality, format conversion |
| Binary | byte modification, truncation, corruption |

Operations are pure functions on in-memory copies, never given file paths. Every attempt is recorded and seeds are stored for reproducibility.

---

# Defensive module: trusted references

1. Validate: magic bytes + full decode **in a separate, resource-limited process**
2. Compute SHA-256, store the original read-only under a random name
3. Sign a **canonical JSON record** (ID, SHA-256, size, format, dimensions, …) with **Ed25519**
4. Store the exact signed string, the signature and the key ID; publish the public key

Decisions use the SHA-256 **inside the signed record**, never a database column.

---

# Classification (first match wins)

| Class | Condition |
|---|---|
| INVALID_FILE | fails validation (format, structure, decoder limits) |
| UNKNOWN | no trusted reference associated (**never "modified"**) |
| REFERENCE_UNTRUSTED | signature, key, canonical-form or consistency check fails |
| AUTHENTIC | SHA-256 = signed SHA-256 |
| MODIFIED | SHA-256 ≠ signed SHA-256 |

Supplementary evidence (metadata diff, pixel statistics, difference image, perceptual distance) is collected **after** the decision and cannot change it.

---

# Live demonstration

1. **Defender** registers `original.jpg` → signed reference
2. **Attacker**: rectangle attack on a copy → download the tampered file
3. **Defender** verifies it → UNKNOWN → names the expected image → **MODIFIED** with a difference image
4. Metadata-only attack → **MODIFIED**, 0 % pixels differ
5. Unchanged copy → **AUTHENTIC**; unregistered image → **UNKNOWN**
6. Alter the reference in the database → **REFERENCE_UNTRUSTED**

<span class="small">Fallback: automated browser test of the same flow (`./scripts/run_e2e.sh`)</span>

---

# Evaluation design

- **Dataset:** 36 seeded, generated images (24 registered, 12 held out), all six formats
- **Attacks:** 28 variants × 24 images = 672 attempts
- **Ground truth from the harness:** tampered ⇔ bytes differ (never the system's own answer)
- **Three modes:** **A** expected original supplied · **B** automatic, in the lab · **C** automatic, outside the lab
- **Plus:** 6 reference-tampering scenarios, timing, SHA-256 benchmark
- **Every rate with a 95 % Wilson interval**

---

# Results: detection

| Mode | Detection rate | False-negative rate | False-positive rate |
|---|---|---|---|
| A — expected reference | 618/618 (CI 99.38–100 %) | 0/618 (CI 0–0.62 %) | 0/48 (CI 0–7.41 %) |
| B — automatic, in lab | 594/594 (CI 99.36–100 %) | 0/594 | 0/48 |
| C — automatic, outside lab | 594/594 (CI 99.36–100 %) | 0/594 | 0/48 |

- 666/666 samples correctly classified in each mode
- Reference tampering: **6/6 detected**, 18/18 controls trusted
- Attacks: 598/598 executed, 74/74 inapplicable attempts refused

<span class="small">The claim is the interval, not "perfect detection".</span>

---

# Results: what the hash cannot do

- **Outside the lab, without the expected original** → 523 modified files are **UNKNOWN**
- **Replacement** is detected only when the expected image is named (24/24 MODIFIED vs 24/24 AUTHENTIC as itself)
- **Invisible changes are flagged:** 60/60 metadata edits and 18/18 PNG conversions were pixel-identical, yet MODIFIED
- **Perceptual hash blind spot:** greyscale conversion → dHash distance **0**

**Timing:** verification median 164.7 ms, of which SHA-256 is about 0.1 ms (≈ 1.2 GiB/s)

---

# How the tests were tested

| Safeguard disabled on purpose | Detected by |
|---|---|
| Ed25519 signature check | 2 failing tests; UI test fails at criterion 14 |
| DB ↔ signed-record consistency | 3 failing tests |
| "Unregistered ⇒ UNKNOWN" | 5 failing tests |
| Original re-hash before attacks | tamper test fails |
| Hash compared on 1 hex char (evaluation) | detection drops to 92.45 % |
| Server role check / UI workspace guard | 3 role tests fail / roles browser test fails |

233 backend tests · 22 frontend tests · 2 browser tests (incl. enforced roles) · Docker run (non-root, read-only, no network)

---

# Limitations

- Verifies **files, not pictures**: benign re-encoding is indistinguishable from tampering
- Cannot link an unknown modified file to its original
- Trust depends on the **private key** (a file with 0600 permissions; no HSM or rotation)
- Says nothing about the **truth of the content** or the **safety** of the file
- One token per role (no individual accounts), POSIX-only decoder limits, synthetic evaluation images

---

# Future work (not implemented)

- HSM/KMS key storage, key rotation with a keyring
- Individual user accounts within the roles, TLS deployment
- C2PA provenance manifests
- Probabilistic forensic indicators for UNKNOWN files
- Stronger, rotation/crop-tolerant similarity hints
- Evaluation on real photographs and third-party editing tools

---

# Conclusion

- A working, tested system meeting all seven specific objectives
- **Exact** detection of byte changes against signed references, measured with confidence intervals
- The limits of hash-based integrity are **shown to the user**, not hidden

<br>

<div class="center">

## Questions

</div>
