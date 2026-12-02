# 7. Limitations, Conclusion and Future Work

## 7.1 Limitations

### 7.1.1 Inherent limitations of the approach

These follow from using a cryptographic hash and a digital signature. They are not defects of the
implementation; the evaluation makes most of them measurable.

| # | Limitation | Consequence | Evidence |
|---|---|---|---|
| L1 | SHA-256 detects byte-level differences, not their intent or nature | "MODIFIED" does not say *what* changed; the supplementary evidence helps a human interpret it | §5.4.4 |
| L2 | Changing a single pixel changes the hash | No tolerance for small edits; any change is a change | single-pixel attack: 24/24 MODIFIED |
| L3 | Recompression can change the hash although the image looks identical | Benign processing (for example, a platform re-encoding uploads) is indistinguishable from tampering at hash level | JPEG q95: perceptual distance 0, still MODIFIED |
| L4 | Removing or editing metadata changes the hash | Metadata-only edits are detected even though the picture is unchanged | 60/60 metadata outputs pixel-identical, all MODIFIED |
| L5 | Format conversion (e.g. PNG → JPEG) changes the hash | Even lossless conversions with identical pixels are MODIFIED | 18/18 PNG conversions pixel-identical, all MODIFIED |
| L6 | An unregistered image is UNKNOWN, not MODIFIED | Without the expected original or a lab record, a modified file cannot be linked to its original | mode C: 523 decodable modified files UNKNOWN |
| L7 | Perceptual hashes can suggest similarity but cannot establish authenticity | Hints are for triage only; dHash misses greyscale conversion and is weak for geometric changes | greyscale distance 0; geometric top-1 hint 36.11 % |
| L8 | A signature protects the reference only while the private key is protected | Anyone who steals the key can forge references | design (§4.7); not mitigated beyond file permissions |
| L9 | A signature does not prove who took the photograph or that it was truthful when registered | AUTHENTIC means "the same file that was registered", nothing more | stated in the UI and every report |
| L10 | A substituted image that is itself registered verifies as authentic *as that image* | Detecting replacement requires knowing which image was expected | replacements: MODIFIED 24/24 with reference, AUTHENTIC 24/24 without |

### 7.1.2 Limitations of this implementation

| Limitation | Notes |
|---|---|
| Single trusted signing key, stored in a file | No key rotation, keyring or HSM/KMS. Old references cannot be verified after a key change |
| One token per role instead of user accounts | The attacker/defender separation is enforced per role, not per person; actions are audited per role. Suitable for a lab exercise, not for internet deployment |
| Local-lab mode separates roles in the UI only | Without role tokens anyone can open either workspace; the interface says so |
| Decoder memory and CPU limits rely on POSIX `resource` | On Windows only the timeout and pixel limit apply |
| Multi-frame images | Attacks and comparisons use the first frame only |
| Metadata attacks | GIF/BMP are unsupported; WebP/TIFF need ExifTool; ExifTool cannot remove all TIFF IFD0 tags; the JPEG Exif thumbnail is not preserved |
| Attacks decode registered originals in-process | These files passed the isolated decoder at registration and every output is re-checked in isolation, but a fully sandboxed attack worker would be stronger |
| SQLite, one process | Adequate for a lab; not designed for concurrent multi-user load |
| No database migration framework | Only an additive v2→v3 migration exists; older databases must be reset |

### 7.1.3 Limitations of the evaluation

* **Synthetic images.** The dataset is procedurally generated, not camera photographs. SHA-256 results do not
  depend on content, but the supplementary statistics and hint accuracy might differ on real photographs.
* **Small control samples.** There were 48 negatives and 6 tamper scenarios, which gives wide intervals.
  Negatives are byte-identical by construction.
* **The lab's own modifications.** Modifications come from the lab's battery, not from third-party editors.
* **One machine.** Timings come from one machine with an in-process client.

## 7.2 Conclusion

The project set out to let an organisation establish a trusted reference for an image, simulate unauthorised
modifications, and reliably detect and report changes. Against its seven specific objectives:

1. **Registration with trusted references** is implemented. Every reference is an Ed25519-signed canonical
   record containing the SHA-256 fingerprint.
2. **An offensive engine** provides 20 controlled operations in six categories. It never modifies originals,
   and every attempt is recorded.
3. **A SHA-256 verification engine** classifies submissions into five well-defined classes.
4. **Modified, replaced, corrupted and unregistered images** are detected and reported as MODIFIED,
   MODIFIED-with-reference, INVALID_FILE and UNKNOWN respectively.
5. **Reports with evidence** are available in the UI, as JSON, as printable HTML and as CSV.
6. **Digital signatures protect reference records.** All six database tampering scenarios were detected.
7. **A controlled evaluation** measured effectiveness and limits, with confidence intervals and a check that
   the evaluation itself detects a broken system.

The central result is a precise one. On 618 modified files, none was accepted as authentic when the expected
original was known (95 % upper bound on the miss rate: 0.62 %), and no unchanged copy was rejected. Just as
important are the boundaries the evaluation makes visible:

* the hash detects *every* byte change, including invisible ones such as metadata edits and lossless
  conversions, and cannot tell harmless processing from malicious editing;
* it cannot link a modified file to its original without either the expected reference or a record of how
  the file was produced;
* it says nothing about the truth of the content or the safety of the file.

The design keeps these boundaries visible to the user. Supplementary evidence explains *what* changed but is
structurally prevented from changing the verdict, and every AUTHENTIC result states what it does not mean.

## 7.3 What was implemented

Everything in Chapters 3 to 6 marked *Implemented* exists in the repository and is covered by automated tests.
The *Partial* items (FR-07 metadata on GIF/BMP and without ExifTool; NFR-05 on Windows; NFR-08 one token per
role; FR-21 enforced only when role tokens are configured) are built with the stated restrictions. Nothing in §7.4 is implemented.

## 7.4 Future improvements (not implemented)

| Area | Proposal | Motivation |
|---|---|---|
| Key management | Store the signing key in an HSM, cloud KMS or OS keystore; support key rotation with a keyring of retired public keys; optionally timestamp signatures | L8; keeps old references verifiable after rotation |
| Users and access | Individual accounts within the existing attacker / defender / admin roles, per-user audit, TLS deployment guidance, rate limiting | NFR-08: one token per role |
| Provenance | Read and verify C2PA manifests; optionally emit a manifest at registration | Records *how* an image changed, not just *that* it changed (§2.7) |
| Forensic signals | Add content-based forensic indicators (e.g. JPEG double-compression traces, copy-move detection) for UNKNOWN files, clearly labelled as probabilistic | Gives some information about unregistered files (L6) |
| Better similarity hints | Use stronger perceptual hashes (pHash, block-mean) or learned embeddings, plus crop/rotation-invariant matching | L7: geometric hint accuracy was 36.11 % |
| Policy-based verdicts | Optional, explicitly separate "visually equivalent" checks (e.g. pixel-identical after decoding) for workflows that accept benign re-encoding | L3–L5; must never be confused with integrity |
| Sandboxing | Run attacks and comparisons in the isolated worker as well; seccomp/namespace restrictions for the worker | Defence in depth (§7.1.2) |
| Scale | PostgreSQL, a migration framework (Alembic), background job queue, server-side thumbnails | Multi-user use |
| Evaluation | Real photograph datasets (with permission), third-party editing tools, more negatives with real-world variation, timing on several machines | §7.1.3 |
| Accessibility | Formal WCAG 2.1 AA audit; dark mode | NFR-12 had a visual review only |
