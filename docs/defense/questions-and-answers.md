# Anticipated Defence Questions

Short, honest answers with pointers to evidence. Where the answer is "no" or "not implemented", say so.

## Concept and scope

**Q1. Isn't this just storing a hash? What is novel?**
Hash comparison itself is established (Tripwire did it for system files in 1994). The contribution is:
- an integrated, tested system that protects each reference with an Ed25519 signature and verifies it on
  every request;
- a controlled offensive laboratory that generates realistic tampered samples;
- precise five-way classification semantics;
- evidence that explains changes without being allowed to influence the verdict (enforced by the code
  structure);
- a reproducible evaluation that measures the method's limits as well as its success (report §2.11, §6.4).

**Q2. Does AUTHENTIC mean the image is safe or genuine?**
No. It means the file is byte-for-byte identical to the registered file, and the signed reference is valid.
It says nothing about malware, steganography, or whether the content was truthful when registered. The UI
and every report state this (§7.1, L9).

**Q3. Why not use perceptual hashing, so harmless recompression is accepted?**
A perceptual hash cannot establish integrity. Visually different images can collide, and the evaluation found
a concrete blind spot: greyscale conversion leaves the dHash unchanged (distance 0). The system uses dHash only
as a hint for UNKNOWN files. A separate "visually equivalent" policy is listed as future work, and must never
be confused with integrity (§7.4).

**Q4. Why is an unregistered image UNKNOWN rather than MODIFIED?**
Without a reference there is nothing to compare against. Calling it "modified" would be an unsupported
accusation, as the brief requires the system not to do. If the user names the image it should be, the same
file becomes MODIFIED (shown in mode A and in `test_unknown_lists_visually_similar_images_as_hint_only`).

## Cryptography and security

**Q5. Why SHA-256 and not MD5 or SHA-1?**
MD5 and SHA-1 have practical collision attacks; the first full SHA-1 collision was published in 2017.
SHA-256 (FIPS 180-4) has no known practical attacks. Integrity against a fixed original relies on
second-preimage resistance (§2.2).

**Q6. What does the signature add if the hash is already stored?**
Anyone who can write to the database could replace the stored hash with the hash of a forgery. In the
evaluation, "both DB hash columns re-pointed to a forgery" would otherwise have made the forgery AUTHENTIC.
The system takes its decision from the fingerprint *inside the signed record*, and checks that the database
columns agree with it. All six tamper scenarios were detected (§6.4.3).

**Q7. What if the attacker re-signs the record with their own key?**
Only the server's trusted key ID is accepted. Re-signing with another key fails ("signed by key …, not by the
currently trusted key …"); this is tested.

**Q8. What if the private key is stolen?**
Then references can be forged. That is the stated limitation L8. Mitigations implemented:
- file mode 0600 and directory 0700, created by exclusive create;
- optional passphrase encryption;
- kept separate from the database and storage;
- never serialised into responses or logs.

Not implemented: HSM/KMS, rotation and timestamping (§7.4).

**Q9. How are malicious image files handled?**
- Format is detected from magic bytes, never from the extension or declared type.
- There are size and pixel limits.
- Decoding runs in a separate Python process with memory, CPU and file-size limits and a timeout, and Pillow
  is restricted to six formats, so EPS/Ghostscript is unreachable.
- SVG is rejected.
- Undecodable files are only ever served as downloads.

Tests include a decompression bomb, truncated and CRC-corrupted files, disguised extensions and a memory
limit that demonstrably triggers (§4.7).

**Q10. Can the offensive lab damage real files?**
Operations receive only in-memory bytes, never paths. Originals are read-only on disk and are re-hashed
before every attack. A test runs every attack variant on PNG and JPEG originals and compares them byte for
byte afterwards. The lab only manipulates registered images that the user uploaded.

**Q11. Is there authentication? Are the attacker and the defender really separated?**
Yes, by role. There are separate attacker and defender workspaces in the interface. With role tokens
configured (`IIS_ATTACKER_TOKEN`, `IIS_DEFENDER_TOKEN`, `IIS_API_TOKEN` for the instructor), the server
checks the role on every endpoint:

* the attacker cannot register, verify or read verification records;
* the defender cannot run attacks, list experiments or see attack versions.

A test checks the full permission matrix. The defender is also never given the lab's records, so a handed-over
file is UNKNOWN until the expected image is named, as it would be in reality.

Two limits remain:

* Without tokens (local-lab mode) the separation is only in the interface, and the UI says so.
* Tokens identify a role, not a person, so there are no individual accounts and no TLS deployment
  (NFR-08 Partial; §7.4).

## Evaluation

**Q12. 100 % detection looks too good. Isn't it suspicious?**
For a cryptographic hash, detecting byte changes is expected; the question is whether the implementation
applies it correctly everywhere. The report gives intervals, not "perfect": a false-negative rate of at most
0.62 % at 95 % confidence for these files. To show the harness *can* fail, it was run against a weakened
build (hash compared on one hex character, references always trusted). It then reported 92.45 % detection
and 0/4 tampered references detected (§6.1.3).

**Q13. Why generated images instead of real photographs?**
Reproducibility (seeded) and permission: the brief forbids using images without permission. SHA-256 results
do not depend on content. The supplementary statistics might, which is a stated threat to validity. Real
images can be evaluated with `--images-dir` (§7.1.3).

**Q14. Only 48 negatives — isn't the false-positive estimate weak?**
Yes; the interval is up to 7.41 %, and the report says so. The negatives are byte-identical by construction.
They test that nothing other than the bytes (file name, declared type, repetition) affects the verdict.

**Q15. How was the ground truth established without trusting the system?**
The harness compares bytes itself and judges decodability with a separate decode. The system's answers are
never used as labels. Registration responses and downloaded attack outputs are cross-checked against the
harness's own SHA-256 values (EVALUATION.md §5).

**Q16. What happens to replaced images?**
If the expected image is named, a replacement is MODIFIED (24/24). Without it, the substituted file is AUTHENTIC
*as the image it actually is* (24/24), which is correct for "is this a registered file?". Detecting
substitution requires knowing what was expected (L10).

**Q17. Why does a metadata edit count as MODIFIED when the picture is identical?**
Because the file changed. The system verifies files, not pictures. All 60 metadata outputs had 0 % pixel
difference and were MODIFIED; the evidence shows exactly which field changed (Figure 5.4).

## Engineering

**Q18. Why SQLite and a single process?**
The brief asked for something that runs on an ordinary computer, without unnecessary infrastructure. SQLite
with foreign keys, CHECK constraints and transactions is sufficient for a lab. PostgreSQL and a job queue are
future work.

**Q19. How do you know the tests are meaningful?**
- There are 217 backend tests, 18 frontend tests and a browser acceptance test.
- Every key safeguard was disabled once, and the corresponding tests failed (signature: 2, consistency: 3,
  UNKNOWN rule: 5, UI test at criterion 14).
- The suite also passes in a Docker container as a non-root user, with a read-only filesystem and no network.

**Q20. What would you do next?**
In order:
1. key management (HSM/KMS, rotation);
2. user accounts and roles;
3. C2PA provenance;
4. probabilistic forensic indicators for UNKNOWN files;
5. evaluation on real photographs and third-party editors (§7.4).
