# Abstract

Digital images are routinely exchanged, stored and re-published, and along the way they can be modified,
replaced, recompressed or stripped of metadata without the recipient noticing. Many basic file-sharing
workflows offer no way to establish a trusted reference for an image and later check whether a submitted
file is byte-for-byte identical to it.

This project designed, implemented and evaluated **Image Integrity**, a web application with two integrated
parts. The **offensive module** is a controlled laboratory. It simulates 20 tampering operations in six
categories (pixel manipulation, geometric transformation, replacement, metadata manipulation, compression and
format conversion, and binary corruption), always on copies of a registered image, and records every run as
an experiment. The **defensive module** registers images as trusted references. Each reference is a SHA-256
fingerprint inside a canonical record signed with Ed25519. Submitted files are classified as AUTHENTIC,
MODIFIED, UNKNOWN, REFERENCE_UNTRUSTED or INVALID_FILE, with supplementary evidence (metadata differences,
pixel statistics, difference images and perceptual similarity) that never overrides the cryptographic result.
Untrusted files are decoded only in a separate, resource-limited process. The attacker and the defender work
in **separate workspaces**, and with role tokens configured the server enforces the separation on every
endpoint: the attacker cannot register or verify, and the defender cannot run attacks or see how a file was
produced. The system is built with FastAPI,
SQLite and Pillow on the backend and React with TypeScript on the frontend.

The system was evaluated with a reproducible, labelled dataset: 36 generated images, 672 attack attempts, and
666 samples verified in each of three settings. When the expected original was supplied, every one of the 618
modified files was flagged (95 % Wilson interval for the detection rate: 99.38–100 %), and none of the 48
unchanged copies was rejected (false-positive interval 0–7.41 %). All six methods of tampering with a trusted
reference were detected. The evaluation also makes the method's limits measurable. Without knowing the
expected original, a modified file can only be reported as UNKNOWN, and a substituted image that is itself
registered verifies as authentic *as that image*. Visually identical changes, such as metadata edits or
lossless format conversion, are flagged because the system verifies files, not pictures. Verification took
a median of 164.7 ms on the test machine, of which SHA-256 hashing took about 0.1 ms.

**Keywords:** image integrity, SHA-256, Ed25519, digital signatures, tamper simulation, file verification,
perceptual hashing.
