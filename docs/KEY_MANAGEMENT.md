# Signing Key Management

Trusted reference records are signed with an **Ed25519** private key. The security of the
REFERENCE_UNTRUSTED check (Milestone 3) depends entirely on this key staying secret: anyone holding it can
forge a "trusted" reference for any file.

## What the implementation does

| Control | Implementation |
|---|---|
| Separate from data | Key file defaults to `backend/keys/`, apart from the database (`backend/data/`) and image storage (`backend/storage/`). A database leak alone does not expose the key. |
| File permissions | Created with exclusive-create and mode `0600`; the key directory is set to `0700`. A warning is logged at startup if the key file is readable by group or others. |
| Never overwritten | Exclusive-create means an existing key is never replaced by a generated one. |
| Encryption at rest (optional) | If `IIS_SIGNING_KEY_PASSPHRASE` is set, the PKCS#8 PEM is encrypted (`BestAvailableEncryption`). A wrong passphrase stops startup. |
| Never exposed | The private key is held in a name-mangled attribute of `ReferenceSigner`. It is never serialised into API responses, logs, `repr()` or the database. Tests assert that no response contains `PRIVATE KEY`. |
| Public key distribution | `GET /api/keys/public` and `backend/keys/reference_signing_key.pub`, so third parties can verify signatures independently. |
| Key identification | `signing_key_id` = first 16 hex characters of SHA-256 over the raw public key. It is stored with each reference, so a key rotation can be detected. |
| Fail closed in production | `IIS_AUTO_GENERATE_SIGNING_KEY=false` makes a missing key a startup error instead of silently creating a new trust anchor. |

## Recommended practice beyond a local lab

These are recommendations. They are **not** implemented in this project:

* Store the key in an HSM, cloud KMS or OS keystore, and sign through that API rather than a key file.
* Supply the passphrase from a secret manager, never from a committed `.env` file.
* Run the API as a dedicated OS user that owns the key file. No other user should be able to read it.
* Back up the key offline. Losing it makes every existing reference unverifiable (fail-safe, but disruptive).
* Key rotation: keep old public keys to verify old references, and re-sign references under the new key.
  Not implemented; listed as future work.

## Limitation

A valid signature proves only that the reference record was created (or last signed) by the holder of the
private key and has not changed since. It does **not** prove who took the photograph, or that the
registered image was truthful when it was registered.
