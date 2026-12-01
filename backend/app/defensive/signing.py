"""Ed25519 key management and signing for trusted reference records.

Key protection model (see docs/KEY_MANAGEMENT.md):

* The private key is stored as PKCS#8 PEM in a file **outside** the database and outside storage/.
* The file is created with mode 0600 using exclusive-create, so an existing key is never overwritten.
* If ``IIS_SIGNING_KEY_PASSPHRASE`` is set the PEM is encrypted (``BestAvailableEncryption``).
* The private key object lives only inside :class:`ReferenceSigner`; it is never serialised into API
  responses, logs, or the database. Only the public key and its identifier are exposed.
"""

from __future__ import annotations

import base64
import hashlib
import logging
import os
import stat
from dataclasses import dataclass
from pathlib import Path

from cryptography.exceptions import InvalidSignature
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey, Ed25519PublicKey

from app.core.errors import SigningKeyError

logger = logging.getLogger(__name__)

ALGORITHM = "Ed25519"


def public_key_id(public_key: Ed25519PublicKey) -> str:
    """Short, stable identifier: first 16 hex chars of SHA-256 over the raw 32-byte public key."""
    raw = public_key.public_bytes(serialization.Encoding.Raw, serialization.PublicFormat.Raw)
    return hashlib.sha256(raw).hexdigest()[:16]


def public_key_pem(public_key: Ed25519PublicKey) -> str:
    return public_key.public_bytes(
        serialization.Encoding.PEM, serialization.PublicFormat.SubjectPublicKeyInfo
    ).decode("ascii")


def verify_signature(public_key: Ed25519PublicKey, message: bytes, signature_b64: str) -> bool:
    """Return True only if ``signature_b64`` is a valid Ed25519 signature of ``message``."""
    try:
        signature = base64.b64decode(signature_b64, validate=True)
    except (ValueError, TypeError):
        return False
    try:
        public_key.verify(signature, message)
    except InvalidSignature:
        return False
    return True


@dataclass(frozen=True)
class SignatureResult:
    signature_b64: str
    key_id: str
    algorithm: str = ALGORITHM


class ReferenceSigner:
    """Holds the private signing key. Construct with :meth:`load_or_create`."""

    def __init__(self, private_key: Ed25519PrivateKey) -> None:
        self.__private_key = private_key
        self.public_key: Ed25519PublicKey = private_key.public_key()
        self.key_id: str = public_key_id(self.public_key)

    def __repr__(self) -> str:  # never leak key material through repr/logging
        return f"ReferenceSigner(key_id={self.key_id!r}, algorithm={ALGORITHM!r})"

    @property
    def public_key_pem(self) -> str:
        return public_key_pem(self.public_key)

    def sign(self, message: bytes) -> SignatureResult:
        signature = self.__private_key.sign(message)
        return SignatureResult(signature_b64=base64.b64encode(signature).decode("ascii"), key_id=self.key_id)

    def verify(self, message: bytes, signature_b64: str) -> bool:
        return verify_signature(self.public_key, message, signature_b64)

    # -- key file handling ------------------------------------------------------------------------------
    @classmethod
    def load_or_create(
        cls,
        private_key_path: Path,
        *,
        passphrase: str | None,
        auto_generate: bool,
        public_key_path: Path | None = None,
    ) -> ReferenceSigner:
        password = passphrase.encode("utf-8") if passphrase else None
        if private_key_path.exists():
            signer = cls(cls._load(private_key_path, password))
            logger.info("Loaded reference signing key %s", signer.key_id)
        elif auto_generate:
            signer = cls(cls._generate(private_key_path, password))
            logger.warning(
                "Generated a NEW reference signing key %s at the configured key path. "
                "Back it up and protect it; references signed by it cannot be verified without it.",
                signer.key_id,
            )
        else:
            raise SigningKeyError(
                "Signing key not found and automatic generation is disabled (IIS_AUTO_GENERATE_SIGNING_KEY)."
            )

        if public_key_path is not None:
            cls._write_public_key(public_key_path, signer.public_key_pem)
        return signer

    @staticmethod
    def _load(path: Path, password: bytes | None) -> Ed25519PrivateKey:
        if os.name == "posix":
            mode = stat.S_IMODE(path.stat().st_mode)
            if mode & (stat.S_IRWXG | stat.S_IRWXO):
                logger.warning("Signing key file is accessible by group/others (mode %o); restrict to 0600.", mode)
        try:
            key = serialization.load_pem_private_key(path.read_bytes(), password=password)
        except (ValueError, TypeError) as exc:
            # Wrong/missing passphrase or corrupt file. Do not include the exception text (may mention paths).
            raise SigningKeyError("Signing key could not be loaded (wrong passphrase or corrupt key file).") from exc
        if not isinstance(key, Ed25519PrivateKey):
            raise SigningKeyError("Signing key is not an Ed25519 private key.")
        return key

    @staticmethod
    def _generate(path: Path, password: bytes | None) -> Ed25519PrivateKey:
        path.parent.mkdir(parents=True, exist_ok=True)
        if os.name == "posix":
            os.chmod(path.parent, stat.S_IRWXU)
        key = Ed25519PrivateKey.generate()
        encryption = (
            serialization.BestAvailableEncryption(password) if password else serialization.NoEncryption()
        )
        pem = key.private_bytes(serialization.Encoding.PEM, serialization.PrivateFormat.PKCS8, encryption)
        fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
        with os.fdopen(fd, "wb") as handle:
            handle.write(pem)
        return key

    @staticmethod
    def _write_public_key(path: Path, pem: str) -> None:
        if path.exists() and path.read_text(encoding="ascii") == pem:
            return
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(pem, encoding="ascii")
