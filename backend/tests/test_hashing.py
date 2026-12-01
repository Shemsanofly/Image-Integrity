import hashlib
import io

from app.core.hashing import digests_equal, is_sha256_hex, sha256_bytes, sha256_file, sha256_stream

# NIST / FIPS 180-2 published test vectors
EMPTY = "e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855"
ABC = "ba7816bf8f01cfea414140de5dae2223b00361a396177a9cb410ff61f20015ad"


def test_known_vectors():
    assert sha256_bytes(b"") == EMPTY
    assert sha256_bytes(b"abc") == ABC


def test_stream_and_file_match_bytes(tmp_path):
    data = bytes(range(256)) * 10_000  # 2.56 MB, crosses several chunk boundaries
    path = tmp_path / "blob.bin"
    path.write_bytes(data)
    expected = hashlib.sha256(data).hexdigest()
    assert sha256_file(path) == expected
    assert sha256_stream(io.BytesIO(data), chunk_size=4096) == expected


def test_single_bit_change_changes_digest():
    data = bytearray(b"image-bytes" * 100)
    original = sha256_bytes(bytes(data))
    data[500] ^= 0x01
    assert sha256_bytes(bytes(data)) != original


def test_helpers():
    assert is_sha256_hex(ABC)
    assert not is_sha256_hex(ABC.upper())
    assert not is_sha256_hex("abc")
    assert digests_equal(ABC, ABC.upper())
    assert not digests_equal(ABC, EMPTY)
