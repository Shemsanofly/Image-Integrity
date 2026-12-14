---
marp: true
theme: default
paginate: true
size: 16:9
title: Image Integrity: two-device demonstration
lang: en
style: |
  section { font-size: 28px; color: #0f172a; background: #ffffff; }
  h1 { color: #0f766e; font-size: 44px; }
  h2 { color: #0f766e; font-size: 34px; }
  table { font-size: 22px; }
  code { font-size: 20px; }
  pre { font-size: 20px; }
  .small { font-size: 18px; color: #334155; }
  .phase { display: inline-block; background: #0f766e; color: #ffffff; padding: 4px 14px; border-radius: 6px; font-weight: 700; font-size: 22px; }
  .kali { color: #7c2d12; font-weight: 700; }
  .ubuntu { color: #1e3a8a; font-weight: 700; }
  section.tight { font-size: 24px; }
  section.tight table { font-size: 20px; }
---

<!-- _paginate: false -->

# Image Integrity: two-device demonstration
## Offensive on Kali, defensive on Ubuntu

Five phases, offensive first, ending with the closing report

<span class="small">Companion runbook: docs/TWO_DEVICE_DEMO.md · github.com/Shemsanofly/Image-Integrity</span>

<!--
Speaker notes: Welcome. This session shows the attacker and the defender on two separate computers.
The attacker tampers with a copy of an image on a Kali machine. The defender checks the file on an
Ubuntu machine, which holds the only trusted reference. The two machines share only the tampered file.
-->

---

# Agenda and timing

| Phase | Machine | What the audience sees | Time |
|---|---|---|---|
| 1. Offensive | Kali | Target seeded, attacker locked, attack run on a copy, file copied | 8 min |
| 2. Defensive | Ubuntu | Trusted reference registered and signed | 4 min |
| 3. Live handover | Kali to Ubuntu | File carried across and verified: UNKNOWN, MODIFIED, AUTHENTIC | 5 min |
| 4. Limit cases | Kali to Ubuntu | Metadata-only edit; a tampered reference | 5 min |
| 5. Reports and close | Ubuntu and Kali | Reports, limitations, evaluation numbers | 3 min |

<span class="small">Total on stage: about 25 minutes. Machine preparation is done before the audience arrives.</span>

<!--
Speaker notes: Phase 1 is the attacker, so it comes first. The attack must exist before the defender
can check it. Phase 2 prepares the defender. Preparation of both machines is groundwork; the audience
sees phases 1 to 5.
-->

---

# How the work is divided

<div class="small">Text version of the diagram, so it reads without the picture:</div>

| | <span class="kali">Kali: attacker</span> | <span class="ubuntu">Ubuntu: defender</span> |
|---|---|---|
| Purpose | Tamper with copies of a target | Hold the trusted reference and check files |
| Role token | `IIS_ATTACKER_TOKEN` | `IIS_DEFENDER_TOKEN` |
| Database | Its own, holds the target copy | Its own, the only trusted references |
| Signing key | Its own, never trusted by the defender | Its own, the trust anchor (back it up) |
| Network | None needed, runs on `127.0.0.1` | None needed, runs on `127.0.0.1` |
| Shared between devices | Only the tampered file | Nothing |

<!--
Speaker notes: The key message is separation. Each machine is complete and independent. The attacker
never receives the defender's key or database. The file on the USB stick is the only thing that moves.
-->

---

<span class="phase">PHASE 1</span>

# Phase 1: the offensive side first

Kali builds the attack before the defender sees anything.

- Prepare Kali and test it
- Seed the target once, then lock the role to attack-only
- Run a controlled tampering on a copy, and copy the tampered file

**Why first:** the defender must check a real file, not one we describe in advance.

<!--
Speaker notes: Phase 1 is the attacking side. Everything the defender later verifies comes from here.
Phase 2 prepares Ubuntu. The live handover is Phase 3.
-->

---

<span class="phase">PHASE 1</span>

# Phase 1: Kali (attacker), preparation

```bash
git clone <repository-url> Image-Integrity
cd Image-Integrity
git checkout claude/busy-gates-s5i7wa
PYTHON=python3.12 ./scripts/setup.sh
./scripts/test.sh
```

- Kali's default Python may not be 3.12. Install it first, for example `uv python install 3.12`, then set `PYTHON` to its path
- Optional ExifTool: `sudo apt install -y libimage-exiftool-perl`

<!--
Speaker notes: The only difference on Kali is the Python version. If python3.12 is missing, install it
with uv or the package manager. Then the same two commands apply.
-->

---

<span class="phase">PHASE 1</span>

# Phase 1: files to carry

| File | Used for | Goes to |
|---|---|---|
| `frontend/e2e/fixtures/original.jpg` | The target image, registered by the defender | Kali (target) and Ubuntu (registration) |
| `frontend/e2e/fixtures/unregistered.png` | A file nobody registered | Ubuntu, for the "unknown" case |

<span class="small">Copy both to a USB stick before the session. The attacker knows which image is protected. That is the threat model.</span>

<!--
Speaker notes: The original is the protected image. The attacker has a copy, as in real life, because
the protected image is usually public. Registering it is what makes it a trusted reference.
-->

---

<span class="phase">PHASE 1</span>

# Phase 1: why the target is seeded first

- Attacks need the target **inside the attacker's own database**
- Only the defender can **register** images, and the attacker role cannot do that
- So the target is registered **once**, before roles are enforced, then the instance is locked

<span class="small">This is the only moment roles are not enforced. Do it before the audience is present.</span>

<!--
Speaker notes: Be open about this. It is a setup step, not a weakness in the demo. After the seeding,
the attacker instance is restarted with only the attacker token, so it cannot register anything.
-->

---

<span class="phase">PHASE 1</span>

# Phase 1: seed, then lock

**3a. Seed the target** (no tokens yet):

```bash
./scripts/run_backend.sh
curl -s -F "file=@frontend/e2e/fixtures/original.jpg" http://127.0.0.1:8000/api/images/register
```

Expected: HTTP 201 with the image ID. Stop the servers.

**3b. Lock as attacker** (same database, do not reset it):

```bash
IIS_ATTACKER_TOKEN='red-<random>' ./scripts/run_backend.sh
```

Enter the attacker token in Settings.

<!--
Speaker notes: Do not run reset_dev_data.sh or run_demo.sh between these steps. Both wipe the data
directory, which would remove the seeded target.
-->

---

<span class="phase">PHASE 1</span>

# Phase 1: checkpoint

| Check | Expected |
|---|---|
| Attacker opens **Targets** | `original.jpg` is listed |
| Attacker registers an image | **403 Forbidden** |
| Defender workspace from the start page | locked |

**Checkpoint:** the attacker sees the target and cannot register.

<!--
Speaker notes: Show the 403 on screen, or from the terminal with the attacker token. This is the
separation being enforced by the server, not just by the interface.
-->

---

<span class="phase">PHASE 1</span>

# Phase 1: run the attack, copy the file

Attacker workspace → **Attack lab** → **Pixel manipulation**

1. *Add rectangle*: x 60, y 60, width 50, height 40
2. *Run attack on a copy*. Expected: **Success**, output is a different file
3. *Download tampered file* → save as `received_photo.png`
4. Copy the file to the USB stick

<span class="small">The original is never touched. The attack works on an in-memory copy.</span>

<!--
Speaker notes: This is the attacker's work. The file on the USB stick is what a real attacker would
hand over to a recipient. Nothing else crosses between the machines.
-->

---

<span class="phase">PHASE 2</span>

# Phase 2: Ubuntu (defender), preparation

```bash
git clone <repository-url> Image-Integrity
cd Image-Integrity
git checkout claude/busy-gates-s5i7wa
./scripts/setup.sh
./scripts/test.sh
```

- Needs Python 3.12, Node.js 20 or newer, and git
- Optional, for metadata attacks on WebP and TIFF: `sudo apt install -y libimage-exiftool-perl`

<span class="small">`setup.sh` creates the Python environment and installs the frontend packages.</span>

<!--
Speaker notes: Run these on Ubuntu, in order. setup.sh is the one-time installer. test.sh runs the
backend test suite, the frontend type check, the frontend unit tests and a production build.
-->

---

<span class="phase">PHASE 2</span>

# Phase 2: start the defender and register the reference

Start the defender instance with its role token:

```bash
IIS_DEFENDER_TOKEN='blue-<random>' ./scripts/run_backend.sh
./scripts/run_frontend.sh   # second terminal
```

In the browser at `http://127.0.0.1:5173`: **Settings** → enter the defender token → save.

Then: **Register image** → `original.jpg` → **Register as trusted reference**.

<!--
Speaker notes: Use a long random value for the token. The example is only a placeholder. Entering the
token in Settings is what makes the browser act as the defender.
-->

---

<span class="phase">PHASE 2</span>

# Phase 2: check the trust anchor

- **Trusted references** → the image → **Check reference signature**
- Expected: **Trusted**

Back up the signing key now:

```bash
cp backend/keys/reference_signing_key.pem ~/image-integrity-key-backup.pem
chmod 600 ~/image-integrity-key-backup.pem
```

**Checkpoint:** the reference is trusted, and the defender menu has no attack functions.

<!--
Speaker notes: The key is the trust anchor. Without it, references signed by it cannot be verified.
Mention that the backup is kept off this machine in a real deployment.
-->

---

<span class="phase">PHASE 2</span>

# Before the handover: checkpoint

**Done when:** `./scripts/test.sh` passes on both computers.

| Check | Ubuntu | Kali |
|---|---|---|
| Tests pass | yes | yes |
| Sample files on USB | yes | yes |

**If a test fails:** stop, fix that machine, run the tests again. Do not start Phase 2 on a broken machine.

<!--
Speaker notes: Say to the audience: "Both machines were checked before we started. Each one works alone,
so the live part only tests the idea, not the setup."
-->

---

<span class="phase">PHASE 3</span>

# Phase 3: live handover, verification on Ubuntu

Defender workspace → **Verify image** → upload `received_photo.png`

| Step | Action | Expected |
|---|---|---|
| 1 | No expected image | **UNKNOWN** (with a "visually similar" hint) |
| 2 | **Verify against this image** | **MODIFIED**, signature valid, difference image |
| 3 | Verify `original.jpg` | **AUTHENTIC** (does not mean safe) |
| 4 | Verify `unregistered.png` | **UNKNOWN**, signature not checked |

<!--
Speaker notes: Say: "The defender does not know how the file was made. Once the expected image is
named, the hash decides." Point out the difference image: the rectangle is highlighted.
-->

---

<span class="phase">PHASE 3</span>

# Phase 3: why the IDs differ between machines

- Kali and Ubuntu have **separate databases**
- The target's ID on Kali means nothing to Ubuntu
- The defender trusts **only Ubuntu's references** and Ubuntu's key

<span class="small">This is the point of the exercise: a file's history cannot be assumed from the file alone.</span>

<!--
Speaker notes: This is the question someone will ask. Answer: the defender cannot link the file to
Kali's database, and does not need to. It checks against its own trusted reference.
-->

---

<span class="phase">PHASE 4</span>

# Phase 4: limit case, a metadata-only edit

Attacker (Kali) → **Metadata manipulation** → *Change metadata fields* → Artist: `Someone Else` → run → download as `artist.jpg`

Defender (Ubuntu) → verify `artist.jpg` against the reference:

- Expected: **MODIFIED**
- **0 %** of pixels differ
- The metadata table shows `EXIF:Artist` changed

<!--
Speaker notes: Say: "The pixels are identical, and the hash still detects the change. That is a
limitation of hashing, and it is a deliberate choice: any change is a change." Refer to limitation L4.
-->

---

<span class="phase">PHASE 4</span>

# Phase 4: limit case, a tampered reference

Stop the Ubuntu backend. In the repository root, change one signed value in the database, as an attacker with write access to the file but **not** the key would:

```bash
backend/.venv/bin/python - <<'EOF'
import sqlite3
c = sqlite3.connect('backend/data/image_integrity.db')
q = "UPDATE trusted_references SET canonical_record = replace(canonical_record, '\"width\":480', '\"width\":481')"
n = c.execute(q).rowcount
c.commit()
print('records altered:', n)
EOF
```

Expected output: `records altered: 1`. Restart the backend, then:

- **Check reference signature** → **NOT trusted**
- Verify `original.jpg` again → **REFERENCE_UNTRUSTED**

<!--
Speaker notes: The genuine file cannot be confirmed against a broken reference. This shows why the
signature matters. The attacker changed the database but could not sign the change.
The width 480 is the width of original.jpg. Check it before the session.
-->

---

<span class="phase">PHASE 5</span>

# Reports and close

**On Ubuntu (defender):**

- **Verification reports** → HTML report for the MODIFIED result (printable)
- *Export CSV*

**On Kali (attacker):**

- **My experiments** → experiment report (HTML)

<span class="small">Optional: the instructor overview on Ubuntu, with the admin token. It only shows Ubuntu's data.</span>

<!--
Speaker notes: Show one HTML report on screen. Then move to the close. The reports are self-contained
evidence that can be printed or filed.
-->

---

<span class="phase">PHASE 5</span>

# Close: what the evaluation shows

- **618 of 618** modified files detected when the expected original was known
- **0 of 48** unchanged copies rejected
- The hash detects **every** byte change, including metadata and lossless conversion, so it cannot tell harmless processing from malicious editing
- It says nothing about whether the content is true or the file is safe

<span class="small">Full method and numbers: docs/EVALUATION.md. Limitations: docs/report/07-limitations-conclusion.md</span>

<!--
Speaker notes: End on the honest boundaries. "AUTHENTIC" means byte-identical to a signed registered
file, nothing more. Pause here for questions.
-->

---

<section class="tight">

# Reset and troubleshooting

**Reset after the session** (on each machine; keeps the signing key):

```bash
./scripts/reset_dev_data.sh
```

| Problem | Fix |
|---|---|
| Port 8000 or 5173 in use | Stop the other server, or set `PORT` and `VITE_BACKEND_URL` |
| "roles not enforced" banner | Restart with the token variable set |
| Attacker gets 403 on Targets | Enter the attacker token, not the defender's |
| Handed-over file rejected | Transfer it byte-for-byte; do not re-save it |

</section>

<!--
Speaker notes: Keep this slide for reference. Do not present it live unless something goes wrong.
-->

---

# Fallback plan

If something fails on stage:

1. Use the screenshots in `docs/report/figures/` for the step that failed
2. Run the automated acceptance test, which does the same flow in about 10 seconds: `./scripts/run_e2e.sh`
3. Show the generated report: `docs/evaluation/results/report.md`

<!--
Speaker notes: Decide before the session which fallback to use. Prefer the screenshots if the network
or a server is the problem. Use the automated test if only the browser is misbehaving.
-->

---

# Questions and where to look

| Question | Where |
|---|---|
| How is it built? | docs/report/04-system-design.md |
| What is verified? | docs/report/06-testing-and-results.md |
| What does it not do? | docs/report/07-limitations-conclusion.md |
| Anticipated questions | docs/defense/questions-and-answers.md |
| Role separation details | docs/ROLE_SEPARATION.md |

<!--
Speaker notes: Thank the audience. Offer the runbook and the slides as the reference after the session.
-->
