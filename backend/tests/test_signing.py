import base64
import json
import os
import stat
from datetime import UTC, datetime

import pytest

from app.core.errors import SigningKeyError
from app.defensive.reference import RECORD_SCHEMA, build_reference_payload, canonical_json, sign_reference
from app.defensive.signing import ReferenceSigner, verify_signature


def _payload(key_id: str, **overrides):
    base = dict(
        image_id="11111111-2222-4333-8444-555555555555",
        sha256="ab" * 32,
        file_size=1234,
        image_format="PNG",
        mime_type="image/png",
        width=10,
        height=20,
        original_filename="photo.png",
        registered_at=datetime(2026, 12, 1, 12, 0, tzinfo=UTC),
        signing_key_id=key_id,
    )
    base.update(overrides)
    return build_reference_payload(**base)


def test_key_generated_with_restrictive_permissions(tmp_path):
    key_path = tmp_path / "keys" / "k.pem"
    signer = ReferenceSigner.load_or_create(
        key_path, passphrase=None, auto_generate=True, public_key_path=key_path.with_suffix(".pub")
    )
    assert key_path.exists()
    assert key_path.with_suffix(".pub").read_text() == signer.public_key_pem
    if os.name == "posix":
        assert stat.S_IMODE(key_path.stat().st_mode) == 0o600
    assert len(signer.key_id) == 16


def test_key_is_persistent_across_loads(tmp_path):
    key_path = tmp_path / "k.pem"
    first = ReferenceSigner.load_or_create(key_path, passphrase=None, auto_generate=True)
    second = ReferenceSigner.load_or_create(key_path, passphrase=None, auto_generate=True)
    assert first.key_id == second.key_id
    message = b"record"
    assert second.verify(message, first.sign(message).signature_b64)


def test_passphrase_protected_key(tmp_path):
    key_path = tmp_path / "k.pem"
    signer = ReferenceSigner.load_or_create(key_path, passphrase="correct horse", auto_generate=True)
    assert b"ENCRYPTED" in key_path.read_bytes()
    again = ReferenceSigner.load_or_create(key_path, passphrase="correct horse", auto_generate=False)
    assert again.key_id == signer.key_id
    with pytest.raises(SigningKeyError):
        ReferenceSigner.load_or_create(key_path, passphrase="wrong", auto_generate=False)
    with pytest.raises(SigningKeyError):
        ReferenceSigner.load_or_create(key_path, passphrase=None, auto_generate=False)


def test_missing_key_without_autogeneration_fails(tmp_path):
    with pytest.raises(SigningKeyError):
        ReferenceSigner.load_or_create(tmp_path / "absent.pem", passphrase=None, auto_generate=False)


def test_repr_does_not_leak_private_key(tmp_path):
    signer = ReferenceSigner.load_or_create(tmp_path / "k.pem", passphrase=None, auto_generate=True)
    assert "PRIVATE" not in repr(signer)
    assert signer.key_id in repr(signer)
    assert not any("private" in name.lower() and not name.startswith("_") for name in vars(signer))


def test_canonical_json_is_deterministic():
    a = canonical_json({"b": 1, "a": [1, 2], "c": "é"})
    b = canonical_json({"c": "é", "a": [1, 2], "b": 1})
    assert a == b == '{"a":[1,2],"b":1,"c":"\\u00e9"}'


def test_reference_payload_contents(tmp_path):
    signer = ReferenceSigner.load_or_create(tmp_path / "k.pem", passphrase=None, auto_generate=True)
    payload = _payload(signer.key_id)
    assert payload["schema"] == RECORD_SCHEMA
    assert payload["algorithm"] == "Ed25519"
    assert payload["registered_at"] == "2026-12-01T12:00:00+00:00"
    with pytest.raises(ValueError):
        _payload(signer.key_id, registered_at=datetime(2026, 12, 1))  # naive datetime


def test_signed_reference_verifies_and_detects_tampering(tmp_path):
    signer = ReferenceSigner.load_or_create(tmp_path / "k.pem", passphrase=None, auto_generate=True)
    signed = sign_reference(signer, _payload(signer.key_id))
    record = signed.canonical_record.encode()
    sig = signed.signature.signature_b64
    assert verify_signature(signer.public_key, record, sig)

    # Tamper with the fingerprint inside the record
    tampered = json.loads(signed.canonical_record)
    tampered["sha256"] = "cd" * 32
    assert not verify_signature(signer.public_key, canonical_json(tampered).encode(), sig)

    # Tamper with the signature itself
    raw = bytearray(base64.b64decode(sig))
    raw[0] ^= 0x01
    assert not verify_signature(signer.public_key, record, base64.b64encode(bytes(raw)).decode())

    # Malformed signature encodings are rejected, not raised
    assert not verify_signature(signer.public_key, record, "not base64!!")
    assert not verify_signature(signer.public_key, record, "")


def test_signature_from_other_key_rejected(tmp_path):
    ours = ReferenceSigner.load_or_create(tmp_path / "a.pem", passphrase=None, auto_generate=True)
    theirs = ReferenceSigner.load_or_create(tmp_path / "b.pem", passphrase=None, auto_generate=True)
    signed = sign_reference(theirs, _payload(theirs.key_id))
    assert not ours.verify(signed.canonical_record.encode(), signed.signature.signature_b64)
