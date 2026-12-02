# Attacker / Defender Separation

The offensive and defensive sides of the system are separated in the **interface** (two workspaces) and,
when role tokens are configured, **enforced by the server** on every endpoint.

## Roles and workspaces

| Role | Token (environment variable) | Workspace | Can | Cannot |
|---|---|---|---|---|
| Attacker (red team) | `IIS_ATTACKER_TOKEN` | **Attacker workspace** `/attacker`: dashboard, targets, attack lab, own experiments | See registered images (targets), run attacks on copies, download tampered files, see own experiments and their reports | Register images, verify files, check references, see verification records, see the defender's statistics or activity |
| Defender (blue team) | `IIS_DEFENDER_TOKEN` | **Defender workspace** `/defender`: dashboard, register, trusted references, verify, verification reports | Register references, verify received files, check reference signatures, see verification reports | Run attacks, see experiments or attack versions (not even their count), use lab records to identify how a file was produced, see the attacker's statistics or activity |
| Instructor (admin) | `IIS_API_TOKEN` | All three, including the **Instructor overview** `/overview` | Everything; may let verification use lab records | — |
| Local lab | *(no token configured)* | All three | Everything | — (the **server does not enforce** roles; the UI shows a banner saying so) |

The start page (`/`) shows the three workspaces and locks those the current token may not use. Tokens are
entered under **Settings** and stored only in the browser.

## How a file passes from attacker to defender

As in reality, the attacker **downloads** the tampered file ("Download tampered file") and gives it to the
defender, who **uploads** it on the Verify page. The two sides share no screen and no records:

* With the defender role, verification **never uses the attack lab's records** (the server ignores
  `use_lab_records`). A tampered file is therefore UNKNOWN unless the defender names the image it is supposed
  to be, or follows the perceptual-similarity hint ("Verify against this image"). Then it is MODIFIED. This is
  the realistic "outside the lab" situation (evaluation mode C).
* The instructor and local-lab mode may tick "Use the attack lab's records" (default on). That reproduces the
  classic lab demonstration, where the system recognises the output of a recorded experiment.
* In local-lab mode (and for the admin) a **"Hand over to defender"** shortcut opens the defender's Verify
  page with the file already loaded. With an attacker token the shortcut is hidden; the attacker has no access
  to the defender workspace.

## Permission matrix (enforced by the server)

| Endpoint | Attacker | Defender | Admin / lab |
|---|---|---|---|
| `GET /api/health`, `/api/keys/public`, `/api/auth/whoami` | ✓ (public) | ✓ (public) | ✓ |
| `GET /api/system/info`, `GET /api/images`, `/api/images/{id}`, `/api/images/{id}/content` | ✓ | ✓ | ✓ |
| `GET /api/reports/summary` | own side only | own side only | both (`scope` narrows) |
| `POST /api/images/register` | 403 | ✓ | ✓ |
| `/api/integrity/*` (verify, records, submission, difference, verify-reference) | 403 | ✓ (lab records never used) | ✓ |
| `GET /api/reports/verification/{id}`, `/export/verifications.csv` | 403 | ✓ | ✓ |
| `/api/attacks/*` (catalogue, run, experiments, outputs) | ✓ | 403 | ✓ |
| `GET /api/images/{id}/versions`, `/api/reports/experiments/{id}`, `/export/experiments.csv` | ✓ | 403 | ✓ |
| `version_count` in image details | number | `null` | number |

Requests without a valid token receive 401 when tokens are configured. Tokens must be distinct and
non-empty (checked at startup), and are compared in constant time. Every row of this table is tested in
`backend/tests/test_roles.py`. The browser test `frontend/e2e/roles.spec.ts` checks the same separation
through the UI.

## Enabling enforcement

Add to `backend/.env` (or the environment), with your own random values:

```bash
IIS_ATTACKER_TOKEN=change-me-red
IIS_DEFENDER_TOKEN=change-me-blue
IIS_API_TOKEN=change-me-instructor
```

Restart the backend, then enter the appropriate token in each browser's Settings page: the red team's browser
gets the attacker token, the blue team's the defender token.

## Limitations

* **Local-lab mode separates the workspaces in the UI only.** Anyone can open either workspace. Set tokens for
  a real exercise.
* **One token per role, not per person.** There are no individual accounts; actions are audited per role, not
  per user.
* **Registered images are shared.** The attacker must see them to choose targets, which matches the threat
  model: the attacker knows which images are protected.
