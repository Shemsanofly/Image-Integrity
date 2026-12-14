# Two-Device Demonstration: Kali (attacker) and Ubuntu (defender)

This plan runs the offensive and defensive sides on **separate computers**. It follows the project as it is
(Milestones 1–6) and was checked end-to-end by a dry run that starts two independent backends, each with its
own database, storage and signing key (see [Verification of this plan](#verification-of-this-plan)).

## Why it is split this way

| | Kali (offensive) | Ubuntu (defensive) |
|---|---|---|
| Role token | `IIS_ATTACKER_TOKEN` | `IIS_DEFENDER_TOKEN` (optional `IIS_API_TOKEN` for the instructor overview) |
| Runs | Attack lab, experiments, tampered outputs | Registration, signing key, trusted references, verification, reports |
| Database | Its own `backend/data/image_integrity.db` | Its own database, the only one that holds trusted references |
| Signing key | Its own, never trusted by the defender | Its own, the trust anchor; back it up |
| Shares with the other side | Only the tampered file (and a copy of `original.jpg` to act as the target) | Nothing except the file it receives |

No network link between the machines is needed. Each device runs its whole stack on `127.0.0.1`. The only
transfer is by hand (USB stick or a copied folder), which is also the realistic situation the project models:
the attacker *hands over* a file, and the defender does not know how it was made.

## Progress overview

Work through the phases in order. Each phase ends with a checkpoint; do not start the next one until it passes.

| Phase | Side | What is done | Checkpoint | Done |
|---|---|---|---|---|
| **1. Offensive** | Kali | Prepare the machine, seed the target, lock it to attack-only, run the attack, copy the tampered file | Attacker sees the target, gets 403 on registration, tampered file in hand | [ ] |
| **2. Defensive** | Ubuntu | Prepare the machine, start the defender, register the trusted reference, check its signature | Reference status *trusted* | [ ] |
| **3. Live handover** | Ubuntu | Verify the handed-over file: UNKNOWN, MODIFIED, AUTHENTIC, UNKNOWN | Four verdicts as expected | [ ] |
| **4. Attack and limit cases** | Kali, then Ubuntu | Metadata-only edit (pixels identical, still MODIFIED); tampered reference | Reference NOT trusted; REFERENCE_UNTRUSTED | [ ] |
| **5. Reports and close** | Ubuntu and Kali | HTML and CSV reports, instructor overview, limitations, evaluation numbers | Reports open | [ ] |

Phase 1 is the offensive side on purpose: the attack comes first, so the defender has something real to check.
The defensive side is prepared in Phase 2, before the file is handed over.

## Phase 1: Offensive side (Kali)

### Step 1: Prepare Kali

Kali's default Python may not be 3.12. Install it with `uv` (already present on many Kali images) or from
the package manager, then run the same steps:

```bash
git clone <repository-url> Image-Integrity
cd Image-Integrity
git checkout claude/busy-gates-s5i7wa
PYTHON=python3.12 ./scripts/setup.sh
./scripts/test.sh
```

If `python3.12` is missing, install it first, for example `uv python install 3.12`, then set `PYTHON` to its
path. Optional ExifTool: `sudo apt install -y libimage-exiftool-perl`.

**Checkpoint:** `./scripts/test.sh` passes on both machines. Do not continue on a machine where it fails.

### Files to carry between machines

Copy these to a USB stick before the session, or put them in a shared folder:

* `frontend/e2e/fixtures/original.jpg`: the target image. The defender registers it on Ubuntu, and the
  attacker needs the same bytes on Kali. The attacker knows which image is protected; that is the threat model.
* `frontend/e2e/fixtures/unregistered.png`: a file nobody registered, for the "unknown" case.

---


Kali needs the target in its own database, which requires registration. Registration is a defender action, and
the attacker role cannot do it. So the target is seeded **once**, before roles are enforced, and then the instance
is restarted attacker-only. This is the only time roles are not enforced, and it happens before the audience is
present.

### Step 2: Seed the target (local-lab mode, no tokens)

```bash
./scripts/run_backend.sh
```

In a second terminal:

```bash
./scripts/run_frontend.sh
```

In the browser at http://127.0.0.1:5173, choose **Attacker workspace** → **Targets** and register the target
through the API (the attacker UI does not offer registration). From a terminal:

```bash
curl -s -F "file=@frontend/e2e/fixtures/original.jpg" http://127.0.0.1:8000/api/images/register
```

Expected: HTTP 201 with the image ID. Stop both servers (Ctrl+C).

### Step 3: Restart enforced as the attacker

Keep the same database (do **not** run `reset_dev_data.sh` or `run_demo.sh`, which wipes its own data):

```bash
IIS_ATTACKER_TOKEN='red-<random>' ./scripts/run_backend.sh
```

In the attacker browser, open **Settings**, enter the attacker token, save. Then check the separation:

* **Targets** lists `original.jpg`;
* the defender workspace is locked on the start page;
* `curl -s -F "file=@frontend/e2e/fixtures/original.jpg" http://127.0.0.1:8000/api/images/register` with
  `-H "Authorization: Bearer red-<random>"` returns **403**.

**Checkpoint:** the attacker sees the target, cannot register, and the defender's dashboard is not reachable.

---


This is the core demonstration (about 8 minutes).

### Step 4: Run the attack and copy the file

Attacker browser → **Attack lab** → **Pixel manipulation** → *Add rectangle* (x 60, y 60, w 50, h 40) → *Run
attack on a copy*. Expected: Status *Success*, *Changed: the output is a different file*. Then **Download
tampered file** and save it as `received_photo.png`.

Copy that file to the USB stick. The original is never touched; the attack works on an in-memory copy.


## Phase 2: Defensive side (Ubuntu)

### Step 1: Prepare Ubuntu

Ubuntu 22.04 or 24.04 with Python 3.12, Node.js 20 or newer, and git:

```bash
git clone <repository-url> Image-Integrity
cd Image-Integrity
git checkout claude/busy-gates-s5i7wa
./scripts/setup.sh
./scripts/test.sh
```

Optional, for metadata attacks on WebP and TIFF (JPEG and PNG work without it):

```bash
sudo apt install -y libimage-exiftool-perl
```


### Step 2: Start the defender and register the reference

Start the defender instance with its role token. Use a long random value; the one below is an example only.

```bash
IIS_DEFENDER_TOKEN='blue-<random>' ./scripts/run_backend.sh
```

In a second terminal:

```bash
./scripts/run_frontend.sh
```

Open http://127.0.0.1:5173, go to **Settings**, enter the defender token and save. Then:

1. **Defender workspace** → **Register image** → `original.jpg` → **Register as trusted reference**.
   Expected: *Trusted reference created and signed*.
2. **Trusted references** → the image → **Check reference signature**. Expected: *Trusted*.
3. Optional: note the public key (`GET /api/keys/public`) for the audience.

Back up the signing key before going further; references signed by it cannot be verified without it:

```bash
cp backend/keys/reference_signing_key.pem ~/image-integrity-key-backup.pem
chmod 600 ~/image-integrity-key-backup.pem
```

**Checkpoint:** the reference is trusted, and the defender cannot open the attack lab (the menu has no attack
functions).

---

## Phase 3: Live handover (Kali → Ubuntu)

### Verify on Ubuntu

Defender browser → **Verify image** → upload `received_photo.png` → **Verify integrity**. There is no lab-records
option for the defender role; the server ignores it anyway.

| Step | Action | Expected |
|---|---|---|
| 1 | Verify `received_photo.png` with no expected image | **UNKNOWN**, with a "visually similar registered image" hint |
| 2 | **Verify against this image** (the hinted image, or the registered original) | **MODIFIED**, signature valid, hashes *Different*, difference image highlights the rectangle |
| 3 | Verify the genuine `original.jpg` against the same reference | **AUTHENTIC**, with the note that this does not mean safe |
| 4 | Verify `unregistered.png` | **UNKNOWN**, signature *not checked* |

Say: *"The defender does not know how the file was made. Once the expected image is named, the hash decides."*

Why the IDs are different: Kali and Ubuntu have separate databases, so the attacker's target ID means nothing to
the defender. The defender only trusts Ubuntu's references and its own key.

---

## Phase 4: Attack and limit cases

### A. Metadata edit (pixels identical, still MODIFIED)

Attacker (Kali) → **Metadata manipulation** → *Change metadata fields*, Artist `Someone Else` → run → download as
`artist.jpg`. Copy to Ubuntu → verify against the reference.

Expected: **MODIFIED**, 0 % pixels differ, the metadata table shows `EXIF:Artist` changed. Say: *"Pixels are
identical; the hash still detects the change. This is a limitation, not a bug."* (limitation L4 in the report)

### B. Tampered reference (database attacker without the key)

Stop the Ubuntu backend (Ctrl+C), then, in the Ubuntu repository root, change one signed value in the database,
as an attacker with write access to the file but not the key would:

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

It should print `records altered: 1`. (If the image is not 480 pixels wide, change the value to match its
`width` in the record first.) Restart the backend with the defender token, then:

* Trusted references → **Check reference signature** → expected: **NOT trusted** (signature mismatch);
* Verify `original.jpg` again → expected: **REFERENCE_UNTRUSTED**.

Say: *"Even the genuine file can't be confirmed against a broken reference."* Before the next session, reset
the data on Ubuntu (see Phase 5). The signing key is kept, so the reference can be registered again.

---

## Phase 5: Reports and close

On Ubuntu (defender):

* **Verification reports** → an HTML report for the MODIFIED result (opens in the browser, printable) → *Export
  CSV*.

On Kali (attacker):

* **My experiments** → an experiment report (HTML) for the pixel attack.

Optional, only on Ubuntu, the instructor overview: restart with `IIS_API_TOKEN` (and the other two tokens, all
distinct). Enter the admin token in Settings. It shows the defender's statistics and the attack statistics only
if the attacks ran on Ubuntu. Kali's experiments are not in Ubuntu's database, so present them from Kali's
report, not as one combined dashboard.

Close with the evaluation: 618 of 618 modified files detected when the expected original was known; 0 of 48
unchanged copies rejected (see [docs/EVALUATION.md](EVALUATION.md)), and the limitations in
[docs/report/07-limitations-conclusion.md](report/07-limitations-conclusion.md).

### Reset after the session

Stop the servers. On each device, keep the key and remove only demo data:

```bash
./scripts/reset_dev_data.sh
```

This removes the database and stored images and keeps the signing key. On Ubuntu, keep the backed-up key; the
references are signed by it.

---

## Troubleshooting

| Problem | Fix |
|---|---|
| Port 8000 or 5173 already in use | Stop the other server (`ss -ltnp \| grep -E ':(8000\|5173)'`), or use `PORT=8001 ./scripts/run_backend.sh` and set `VITE_BACKEND_URL=http://127.0.0.1:8001` for the frontend |
| Browser says *roles not enforced* | The instance was started without tokens; restart with the token variable set |
| Attacker gets 403 on Targets | Enter the attacker token in Settings, not the defender's |
| Verify returns UNKNOWN after *Verify against this image* | The expected image was not chosen; it must be registered on the same device (Ubuntu) |
| Handed-over file rejected as invalid | Transfer it byte-for-byte (USB, `scp`, or a copy); do not open and re-save it |
| "Database schema version … cannot be migrated" | Old database from Milestone 1; run `./scripts/reset_dev_data.sh` |

---

## Verification of this plan

A dry run of the handover was performed on one machine, with the Kali and Ubuntu roles as two separate backend
processes, each with its own database, storage and signing key, and no shared state other than the copied file.
The following all passed:

* Kali: the attacker can list targets; registration is refused with 403; an unauthenticated attack is refused
  with 401; an attack on a copy succeeds and produces the expected tampered file.
* Ubuntu: the defender cannot run attacks (403); registration succeeds; the handed-over file is UNKNOWN without
  an expected image and MODIFIED with one; the genuine original is AUTHENTIC; the unregistered file is UNKNOWN;
  the reference signature is trusted.

Not yet verified: the same steps on physical Kali and Ubuntu machines, and the browser pages (the UI was not
exercised in the dry run). Run Phases 1–3 once on the real machines before the presentation.
