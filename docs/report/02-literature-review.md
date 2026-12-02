# 2. Literature Review

This chapter reviews the concepts and standards the system builds on and positions the project relative to
existing approaches. Citations refer to [References](references.md). The review is deliberately limited to
sources that could be identified precisely. A final submission should extend it with sources from the
institution's library and check each entry against the publisher's record.

## 2.1 Integrity, authenticity and provenance

Three related properties are often conflated:

* **Integrity:** the file has not changed since a reference point. This is a property of bytes.
* **Authenticity of origin:** the file comes from a claimed source, such as a camera or publisher.
* **Truthfulness of content:** the scene depicted is real and unaltered.

Cryptographic hashing directly addresses integrity. Digital signatures add authenticity *of a record*: whoever
holds the signing key vouched for it. Neither establishes truthfulness. This project addresses integrity, uses
signatures to protect its own reference records, and states the remaining gaps explicitly (Chapter 7).

## 2.2 Cryptographic hash functions

A cryptographic hash function maps input of any length to a fixed-length digest. Its security is usually stated
in terms of three properties, defined and related formally by Rogaway and Shrimpton [RS04]:

* **preimage resistance:** given a digest, it is infeasible to find an input with that digest;
* **second-preimage resistance:** given an input, it is infeasible to find a *different* input with the same
  digest;
* **collision resistance:** it is infeasible to find any two inputs with the same digest.

For integrity verification against a fixed, registered original, the relevant property is second-preimage
resistance: an attacker would need a different file with the same digest as the registered one. SHA-256 is
specified in FIPS 180-4 [NIST15] and produces a 256-bit digest.

Hash functions are retired when practical attacks appear. The first practical collision for full SHA-1 was
published by Stevens et al. in 2017 [SBK+17]. This is one reason the project uses SHA-256 rather than SHA-1
or MD5. A collision attack is not by itself a second-preimage attack, but it erodes confidence in a function's
long-term security.

A cryptographic hash is deliberately sensitive to *any* change. A single flipped bit produces an unrelated
digest. This is what makes it precise for integrity checking and useless for judging visual similarity.

## 2.3 Digital signatures and Ed25519

A stored hash is only as trustworthy as the place where it is stored. Anyone who can change the stored hash
can make a forged file look authentic. Digital signatures bind a record to the holder of a private key, so a
modified record no longer verifies under the corresponding public key.

The **Edwards-curve Digital Signature Algorithm (EdDSA)** and its instance **Ed25519** are specified in
RFC 8032 [JL17]. The scheme was introduced by Bernstein et al. [BDL+12], with design goals of high speed,
small keys and signatures (32-byte public keys, 64-byte signatures), and deterministic signing that does not
depend on a random number generator at signing time. NIST approved EdDSA in FIPS 186-5 [NIST23].

These properties suit this project: signatures are small enough to store per image, verification is fast
enough to run on every request, and there is no per-signature randomness to get wrong. A signature does not
protect against theft of the private key. Key protection is therefore part of the design (§4.7).

## 2.4 File integrity monitoring

Comparing files against a database of trusted fingerprints is an established security technique. Tripwire,
described by Kim and Spafford [KS94], records cryptographic checksums of system files and later reports any
file whose checksum differs. It also identifies the protection of the checksum database as a central concern.

This project applies the same principle to images submitted through a web application, and protects each
fingerprint record individually with a digital signature rather than relying only on storage protection.

## 2.5 Image forensics

Forensic methods try to detect manipulation from the image content alone, without a registered original.
Farid's survey [Far09] groups them by the traces they exploit, such as pixel-level correlations,
compression artefacts, camera characteristics, physical lighting and geometric consistency. Fridrich et al.
[FSL03] detect *copy-move* forgeries, where regions of the same image are duplicated. Lukáš et al. [LFG06]
identify the source camera from its sensor pattern noise.

These methods answer a different question from this project: "does this image show signs of manipulation?"
rather than "is this the registered file?" They work without prior registration, but they are probabilistic,
depend on the type of manipulation, and can be defeated by an informed adversary. Hash-based verification is
exact but needs a reference. The two approaches are complementary; combining them is listed as future work
(§7.4).

## 2.6 Perceptual hashing

Perceptual hashes produce similar digests for visually similar images, so they survive recompression or
resizing. Zauner [Zau10] describes and benchmarks several perceptual image hash functions. The *difference
hash* (dHash) used in this project compares the brightness of horizontally adjacent pixels on a downscaled
greyscale image; it was popularised by Krawetz [Kra13].

Perceptual hashes cannot establish integrity. Visually different images can collide, and the evaluation in
this project shows the opposite blind spot too: greyscale conversion leaves the dHash unchanged because the
hash is computed on luminance (§6.4.4). In this system the perceptual hash is used only as a *hint*: for an
UNKNOWN file, it suggests which registered image it may be a modified version of. It never influences a
classification.

## 2.7 Content provenance standards

The Coalition for Content Provenance and Authenticity (C2PA) specifies a way to embed cryptographically signed
provenance manifests inside media files [C2PA], so that capture devices and editing tools can record a chain
of claims about a file's origin and edits. Provenance manifests travel with the file and describe its history.

This project instead keeps references in a separate, organisation-controlled store, and verifies exact
identity rather than recording edit history. That makes it simpler and independent of tool support, but it
cannot describe what happened between registration and submission. Interoperating with C2PA manifests is
future work (§7.4).

## 2.8 Image formats and metadata

The offensive and defensive modules must understand the container formats involved:

* **JPEG** [ITU92] stores image data as entropy-coded segments after a sequence of marker segments. Metadata
  lives in application segments: APP1 for Exif and XMP, APP2 for ICC profiles, APP13 for IPTC/Photoshop.
* **PNG** [W3C03] is a sequence of typed chunks with CRC-32 checksums. Text metadata is stored in
  `tEXt`/`zTXt`/`iTXt` chunks, timestamps in `tIME`, and Exif in `eXIf`.
* **Exif** [CIPA19] defines camera and image metadata tags in a TIFF-structured block, such as
  ImageDescription, Artist, Copyright, Software, DateTime and DateTimeOriginal.

These structures make it possible to change metadata *without* re-encoding pixel data. The offensive module
uses this to isolate metadata-only changes (§5.3.4), and the evaluation shows such changes are invisible
visually yet always change the SHA-256 (§6.4.4).

## 2.9 Secure handling of untrusted uploads

Image parsers are complex, and files are attacker-controlled. The OWASP File Upload Cheat Sheet [OWASP]
recommends, among other things:

* validating the file type from content rather than from the extension or declared type;
* limiting file size;
* renaming files on the server;
* storing uploads outside the web root;
* restricting what the application does with uploaded content.

A *decompression bomb* is a small file that expands to an enormous image when decoded; Pillow raises an error
for images above a configurable pixel limit [Pil]. Some image libraries can also delegate certain formats to
external programs. Pillow, for example, uses Ghostscript for EPS. Restricting which decoders may run therefore
also matters.

The system applies these controls (§4.7): magic-byte detection, size limits, random internal names, storage
outside any public directory, an explicit format allow-list for the decoder, and decoding in a separate
process with memory, CPU and time limits.

## 2.10 Statistical reporting of detection rates

Detection experiments on finite samples often observe 0 % or 100 %. The usual normal-approximation (Wald)
confidence interval for a proportion behaves poorly at these extremes. Brown, Cai and DasGupta [BCD01] compare
interval methods and recommend the Wilson score interval [Wil27] among others. This project reports every rate
with a 95 % Wilson interval, so that an observed 100 % is read as "at least the lower bound", not as
"perfect".

## 2.11 Positioning of this project

| Approach | Needs a prior reference? | Detects | Precision | Weakness |
|---|---|---|---|---|
| Image forensics | No | signs of manipulation in content | probabilistic | manipulation-specific; can be evaded |
| Perceptual hashing | Yes (for matching) | visual similarity | approximate | cannot establish integrity; blind spots |
| Embedded provenance (C2PA) | No (manifest travels with file) | signed history claims | exact for signed claims | needs tool support; can be stripped |
| File integrity monitoring (this project's basis) | Yes | any byte change | exact | cannot say *what* changed or link an unknown file to its original |

The project's contribution is an integrated, testable laboratory that combines:

* hash-based integrity verification with signed references;
* a controlled offensive module that generates realistic tampered samples;
* supplementary visual and metadata evidence that is explicitly kept from influencing the decision;
* a reproducible evaluation that quantifies both effectiveness and limits.
