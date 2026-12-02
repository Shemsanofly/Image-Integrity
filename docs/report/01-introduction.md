# 1. Introduction

## 1.1 Background of the study

Images are evidence in many settings: insurance claims, news reporting, academic submissions, inspection
records, product listings and legal correspondence. They pass through e-mail, cloud storage, messaging
applications, content-management systems and image-processing pipelines. Each step can change the file:
legitimately (thumbnailing, recompression, metadata stripping by a platform) or maliciously (editing content,
swapping the file, altering timestamps or authorship fields).

Two broad families of techniques address this. **Forensic analysis** examines image *content* for traces of
manipulation, such as resampling, inconsistent noise or duplicated regions (Chapter 2). It needs no prior
knowledge of the original, but it is probabilistic and can be defeated. **Integrity verification** compares a
file with a previously recorded trusted reference. It cannot say anything about images that were never
registered, but for those that were, a cryptographic hash gives a precise and practically unforgeable answer
to one question: *is this exactly the same file?*

This project takes the second approach and combines it with a controlled offensive laboratory. The laboratory
generates realistic tampered samples, so the defensive behaviour can be demonstrated, tested and measured.

## 1.2 Problem statement

> How can an organisation establish a trusted reference for a digital image, simulate unauthorised
> modifications, and reliably detect and report changes when that image is submitted again?

Three sub-problems follow:

1. **Trust anchoring.** A stored fingerprint only helps if the fingerprint itself cannot be silently replaced.
   The reference must be protected, not just recorded.
2. **Precise semantics.** "Authentic" must mean something exact and defensible, and the system must not
   overstate it: it is not a statement about safety, malware or truthfulness of content. Unregistered files
   must not be reported as "modified".
3. **Safe handling of untrusted input.** Submitted files are attacker-controlled. Parsing them must not
   endanger the service.

## 1.3 Objectives

**General objective.** To develop an integrated image integrity security system capable of simulating image
tampering and detecting unauthorised changes through cryptographic fingerprinting and supporting image
analysis.

**Specific objectives** (from the project brief), with where each is met:

| # | Specific objective | Delivered in |
|---|---|---|
| 1 | Develop an image registration mechanism that creates trusted reference records | §4.4, §5.4.1 |
| 2 | Implement an offensive engine capable of performing controlled image modifications | §5.3 |
| 3 | Develop a defensive verification engine using SHA-256 | §5.4.2 |
| 4 | Detect modified, replaced, corrupted and unregistered images | §5.4.3, §6.4 |
| 5 | Implement integrity verification reports with evidence | §5.4.4, §5.6 |
| 6 | Protect trusted reference records against unauthorised modification using digital signatures | §5.4.1, §6.4.3 |
| 7 | Evaluate the effectiveness and limitations of the system through controlled experiments | §6.3–§6.4, Chapter 7 |

## 1.4 Research questions

* **RQ1.** Does the defensive module flag every submitted file whose bytes differ from the registered original,
  and only those?
* **RQ2.** Does it assign the correct class (AUTHENTIC, MODIFIED, UNKNOWN, REFERENCE_UNTRUSTED, INVALID_FILE)?
* **RQ3.** How does the outcome depend on whether the expected original is known?
* **RQ4.** Does Ed25519 signing of reference records detect tampering by an attacker who can write to the
  database but does not hold the private key?
* **RQ5.** How reliably does the offensive module execute its operations, and does it correctly refuse
  operations that do not apply to an image?
* **RQ6.** What do verification and SHA-256 hashing cost in time?

## 1.5 Scope

**In scope (implemented):**

* registration of JPEG, PNG, GIF, WebP, BMP and TIFF images as Ed25519-signed SHA-256 references;
* 20 tampering operations in six categories, applied only to copies, with recorded experiments;
* verification with five classifications and supplementary evidence;
* a web interface with separate **attacker** and **defender** workspaces plus an instructor overview, with
  role-based access control enforced by the server when role tokens are configured;
* reports (JSON, printable HTML, CSV export) and an audit log;
* automated tests and a reproducible controlled evaluation.

**Out of scope:**

* malware detection, steganography detection, or claims about whether an image is safe;
* forensic detection of manipulation in images that were never registered;
* proving who took a photograph, or whether a registered image was truthful when registered;
* exploit development against image parsers;
* individual user accounts and internet deployment (one token per role is provided, not per person);
* SVG and other active or vector formats.

## 1.6 Structure of this report

* **Chapter 2** reviews the relevant literature and standards.
* **Chapter 3** states the requirements.
* **Chapter 4** presents the design, with architecture, use-case, activity, sequence and ER diagrams.
* **Chapter 5** describes the implementation methodology and the offensive and defensive modules.
* **Chapter 6** describes the testing methodology and the experimental results.
* **Chapter 7** discusses limitations, concludes, and lists future improvements, kept separate from what was
  implemented.
