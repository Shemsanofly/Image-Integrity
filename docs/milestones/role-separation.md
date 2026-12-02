# Delivery Report: Separate Attacker and Defender Interfaces

## What was asked

The offensive and defensive modules were separate in the backend. The web interface, however, was a single
application with one shared token, so the attacker and the defender used the same screens. The requested
change was a real separation between the two roles.

## What was delivered

### Interface

The start page offers three workspaces.

* **Attacker workspace** (red team): dashboard, targets, attack lab and my experiments.
* **Defender workspace** (blue team): dashboard, register image, trusted references, verify image and
  verification reports.
* **Instructor overview**: both sides' figures and all reports.

Each workspace has its own navigation, dashboard and colour. No link crosses between the attacker and
defender workspaces. The old routes (`/lab`, `/verify`, …) redirect into the new workspaces.

### Server enforcement

Three role tokens are available:

* `IIS_ATTACKER_TOKEN`
* `IIS_DEFENDER_TOKEN`
* `IIS_API_TOKEN` (admin / instructor)

When any of them is set, every endpoint except `health`, `keys/public` and `auth/whoami` requires a valid
token. A request without a valid token gets 401; a request with the wrong role gets 403. The tokens must be
different from each other and must not be empty.

`GET /api/auth/whoami` tells the interface which workspaces to unlock. It only decides what the UI shows;
access is decided by the server.

### What the defender is not told

* **No lab records.** The lab's records are never used to find a reference for the defender role. A
  handed-over tampered file is UNKNOWN until the defender names the expected image or picks it from the
  similarity hint.
* **No attack versions.** Attack versions and their count are not visible to the defender.
* **Scoped dashboards.** Dashboards and recent activity show only the caller's own side. The `scope`
  parameter can narrow a summary but never widen it.

### Hand-over

The attacker downloads the tampered file and the defender uploads it. Protected images, reports and
downloads are fetched with the token, because `<img>` tags and plain links cannot carry a bearer token.

### Local-lab mode

Without tokens, separation is in the interface only. A banner and the start page say that roles are not
enforced. The full permission matrix is in [../ROLE_SEPARATION.md](../ROLE_SEPARATION.md).

## Verification

| Check | Result |
|---|---|
| Backend tests (`./scripts/test.sh`) | 233 passed (181 test functions), including 16 cases in `test_roles.py`. They cover the permission matrix for 21 requests × 4 callers, the red/blue exercise without lab records, the scoped summaries, the hidden versions and the token validation |
| Frontend unit tests | 22 passed (`workspaces.test.ts` added) |
| Type-check and production build | clean |
| Browser tests (`./scripts/run_e2e.sh`) | 2 passed. `acceptance.spec.ts` runs the 14 criteria through the separate workspaces in local-lab mode. `roles.spec.ts` runs against a second server with role tokens |
| Mutation: server role check admits every role | 3 role tests failed |
| Mutation: UI workspace guard unlocks every workspace | the enforced-roles browser test failed |

## Defects found during this change

| Defect | Found by | Fix |
|---|---|---|
| An empty token passed validation (`SecretStr("")` is falsy) | `test_role_tokens_must_differ` | Test for `None` explicitly |
| In local-lab mode the defender dashboard listed attack events | Review of the recaptured screenshots | Summary `scope` parameter; each dashboard requests only its own side |
| Vite 8 refused a second dev server for the same project (needed for the enforced-roles test) | First e2e run | `--bypass-lock` in the Playwright config |

## Documentation updated

* **Report:**
  * new FR-21; NFR-08 and NFR-13 updated;
  * architecture and use-case diagrams, plus three new threat-model rows;
  * §5.5 rewritten, with figures 5.6–5.8;
  * test inventory and mutation rows;
  * limitations and future work.
* **Other documents:** README, `.env.example`, `ROLE_SEPARATION.md`, demo script (now including an optional
  enforced-roles segment), defence slides (new slide) and Q&A (Q11).
* **Decisions** D45–D48 in `IMPLEMENTATION_PLAN.md`. The figures were recaptured from the separated
  interface, and the DOCX and slides PDF were rebuilt.

## Limitations (honest)

* **One token per role.** There are no individual accounts, so actions are audited per role, not per person.
* **Local-lab mode is not enforced.** The separation there is a matter of interface, not security.
* **Docker run not repeated.** The Docker test run was last done before this change, with 217 tests.
