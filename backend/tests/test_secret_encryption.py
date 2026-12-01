import base64

import pytest
from cryptography.fernet import Fernet

from app.modules.two_factor.encryption import SecretEncryptionError, decrypt_secret, encrypt_secret
from app.modules.two_factor.secret_manager import encode_secret

SECRET = encode_secret(b"12345678901234567890")


@pytest.fixture
def key():
    return Fernet.generate_key()


@pytest.mark.parametrize("as_text", [True, False])
def test_roundtrip(key, as_text):
    key = key.decode("ascii") if as_text else key
    token = encrypt_secret(SECRET, key)
    assert isinstance(token, str)
    assert SECRET not in token
    assert decrypt_secret(token, key) == SECRET


def test_randomized_ciphertext(key):
    one, two = encrypt_secret(SECRET, key), encrypt_secret(SECRET, key)
    assert one != two
    assert decrypt_secret(one, key) == decrypt_secret(two, key) == SECRET


def test_wrong_key(key):
    token = encrypt_secret(SECRET, key)
    with pytest.raises(SecretEncryptionError):
        decrypt_secret(token, Fernet.generate_key())


def test_tampered_ciphertext(key):
    raw = bytearray(base64.urlsafe_b64decode(encrypt_secret(SECRET, key)))
    raw[-1] ^= 1
    with pytest.raises(SecretEncryptionError):
        decrypt_secret(base64.urlsafe_b64encode(raw).decode("ascii"), key)


@pytest.mark.parametrize("bad", [None, b"", "", 42, "é"*44, "A"*44, b"A"*43,
    b"A"*43+b"!", b"A"*42+b"=="])
def test_bad_key(bad):
    with pytest.raises(SecretEncryptionError):
        encrypt_secret(SECRET, bad)
    with pytest.raises(SecretEncryptionError):
        decrypt_secret("invalid", bad)


@pytest.mark.parametrize("value", [None, 1, b"token", "", "!", "é", "A"*513, SECRET])
def test_invalid_ciphertext(key, value):
    with pytest.raises(SecretEncryptionError):
        decrypt_secret(value, key)


@pytest.mark.parametrize("payload", [b"", b"not-base32", b"\xff", b"a"*32])
def test_authenticated_but_invalid_payload(key, payload):
    token = Fernet(key).encrypt(payload).decode("ascii")
    with pytest.raises(SecretEncryptionError):
        decrypt_secret(token, key)


def test_reject_noncanonical_token(key):
    token = encrypt_secret(SECRET, key)
    for invalid in (token+"\n", token+"!", token+"="):
        with pytest.raises(SecretEncryptionError):
            decrypt_secret(invalid, key)


def test_bad_secret(key):
    with pytest.raises(ValueError):
        encrypt_secret("invalid", key)
