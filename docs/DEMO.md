# Demonstration Script

A repeatable, roughly 12-minute live demonstration of the complete workflow (acceptance criteria 1–14 of
the brief) through separate attacker and defender workspaces. The same flow is automated in `frontend/e2e/acceptance.spec.ts`, which is also the fallback if
the live demo fails.

## Before the session

| Check | Command or action |
|---|---|
| Dependencies installed | `./scripts/setup.sh` (once) |
| All tests pass | `./scripts/test.sh` |
| Browser tests pass | `./scripts/run_e2e.sh` |
| Fallback material ready | screenshots in `docs/report/figures/`, a generated report in `docs/evaluation/results/report.md` |
| Start the demo | `./scripts/run_demo.sh`, then open http://127.0.0.1:5173 |

`run_demo.sh` uses its own `demo-data/` directory and wipes it on each start (`--keep` reuses it), so the
dashboard starts empty and no real data is touched.

Sample files: `frontend/e2e/fixtures/original.jpg` (to register) and `frontend/e2e/fixtures/unregistered.png`
(never registered).

## Script

The attacker and the defender work in **separate workspaces**. The demo switches between them with
*Switch workspace* in the sidebar. The tampered file passes from one side to the other as a download and an
upload, just as it would between two real people.

| Time | Step | Say / show | Expected result | Criterion |
|---|---|---|---|---|
| 0:00 | Start page | "Two separate sides: the red team attacks copies, the blue team registers and verifies. Integrity here means byte-for-byte identity with a signed reference, not malware scanning and not truthfulness." | *Choose your workspace*: attacker, defender, instructor overview; banner "roles not enforced" (local-lab mode) | — |
| 0:45 | **Defender workspace** → *Register image* → `original.jpg` → *Register as trusted reference* | "The browser computes its own SHA-256 before upload" | "Trusted reference created and signed"; local and server hashes identical; signed canonical record visible. The defender's menu has no attack functions | 1, 2 |
| 2:00 | *Switch workspace* → **Attacker workspace** → *Targets* → *Attack a copy* → **Pixel manipulation** → *Add rectangle* (x 60, y 60, w 50, h 40) → *Run attack on a copy* | "The original is never touched; the attack works on an in-memory copy" | Status Success; "Changed: the output is a different file"; before/after previews; experiment recorded | 3–6 |
| 3:00 | *Download tampered file* | "This file is what the attacker hands over" | File saved | — |
| 3:30 | *Switch workspace* → **Defender** → *Verify image* → upload the downloaded file; untick *Use the attack lab's records* → *Verify integrity* | "A real defender does not know how the file was made" | **UNKNOWN**, with a "visually similar registered image" hint | 13 (realistic case) |
| 4:15 | *Verify against this image* | "Once the expected image is named, the hash decides" | **MODIFIED**, valid signature, hashes "Different", difference image highlights the rectangle | 7–10 |
| 5:15 | Attacker → **Metadata manipulation** → *Change metadata fields*, Artist "Someone Else" → run → download; Defender → verify it (lab records ticked) | "Pixels are identical; only the Artist field changed" | **MODIFIED**; 0 % pixels differ; metadata table shows EXIF:Artist changed | (limitation L4) |
| 6:45 | Defender → *Verify image* → `original.jpg` | "An unchanged copy" | **AUTHENTIC**, with the note that this does not mean safe | 12 |
| 7:30 | Defender → *Verify image* → `unregistered.png` | "Never registered — the system must not call it modified" | **UNKNOWN**, signature "not checked" | 13 |
| 8:15 | Defender → *Trusted references* → the image → **Check reference signature** | "The reference is trusted" | Trusted | — |
| 8:45 | Simulate an attacker with database access but no key (command below) → *Check reference signature* again | "The attacker changed one value in the signed record" | **Reference NOT trusted**: signature mismatch, column mismatch | 14 |
| 9:30 | Verify `original.jpg` again | "Even the genuine file can't be confirmed against a broken reference" | **REFERENCE_UNTRUSTED** | 14 |
| 10:15 | Trusted reference page | "The original is unchanged" | Stored SHA-256 still equal to the registration value | 11 |
| 10:45 | Defender → *Verification reports* → *HTML* report for the MODIFIED result; *Export CSV* | Printable, self-contained evidence | Report opens; CSV downloads | — |
| 11:15 | *Switch workspace* → **Instructor overview** | Both sides' counters; attack statistics chart (table view) | — | — |
| 11:45 | Close | Point to the evaluation results (618/618 detected, 0/48 false positives, with intervals) and the limitations | — | — |

### Optional: enforced roles (about 2 minutes)

In local-lab mode anyone can open both workspaces. To show that the **server** enforces the separation,
restart the demo with role tokens:

```bash
IIS_ATTACKER_TOKEN=red-demo IIS_DEFENDER_TOKEN=blue-demo IIS_API_TOKEN=admin-demo ./scripts/run_demo.sh
```

Open *Settings*, enter `red-demo` and save:

* the defender workspace and the overview are locked on the start page;
* opening `/defender/verify` directly shows "not permitted", and the API answers 403.

Enter `blue-demo`:

* the attack lab is locked;
* the *Use the attack lab's records* option is gone, so a handed-over file is UNKNOWN until the expected image
  is chosen.

The permission matrix is in [ROLE_SEPARATION.md](ROLE_SEPARATION.md).

### Simulating the attacker (step at 8:45)

Run in a second terminal from the repository root. It changes the width inside one signed record in the
demo database, exactly as an attacker with write access to the database could:

```bash
backend/.venv/bin/python -c "import sqlite3; c=sqlite3.connect('demo-data/data/demo.db'); n=c.execute(\"UPDATE trusted_references SET canonical_record=replace(canonical_record,'\\\"width\\\":480','\\\"width\\\":481')\").rowcount; c.commit(); print('records altered:', n)"
```

It should print `records altered: 1`.

## If something goes wrong

| Problem | Recovery |
|---|---|
| Port already in use | Stop other servers (`./scripts/run_backend.sh` or `run_frontend.sh` sessions) and restart `run_demo.sh` |
| Upload rejected | Check the file is one of the fixtures; any rejection message is part of the demo (e.g. an SVG shows `unsupported_format`) |
| Demo state is confusing | `Ctrl+C`, then `./scripts/run_demo.sh` to start fresh (about 10 s) |
| Live demo fails completely | Run `./scripts/run_e2e.sh` (same flow, automated, about 10 s) and walk through `docs/report/figures/` |

## Questions to expect

See [defense/questions-and-answers.md](defense/questions-and-answers.md).
