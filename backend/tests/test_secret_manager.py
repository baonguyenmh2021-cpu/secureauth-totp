import base64

import pytest

from app.modules.two_factor.secret_manager import decode_secret, encode_secret, generate_secret

KEY = b"12345678901234567890"  # public RFC 4226 fixture


def test_known_encoding():
    assert encode_secret(KEY) == "GEZDGNBVGY3TQOJQGEZDGNBVGY3TQOJQ"
    assert decode_secret(encode_secret(KEY)) == KEY


def test_generated_secret_is_canonical():
    secret = generate_secret()
    assert len(secret) == 32
    assert len(decode_secret(secret)) == 20
    assert encode_secret(decode_secret(secret)) == secret


def test_generation_uses_csprng(monkeypatch):
    calls = []
    def fake(n):
        calls.append(n)
        return bytes([len(calls)]) * n
    monkeypatch.setattr("app.modules.two_factor.secret_manager.secrets.token_bytes", fake)
    first, second = generate_secret(), generate_secret()
    assert calls == [20, 20]
    assert decode_secret(first) == b"\x01" * 20
    assert decode_secret(second) == b"\x02" * 20


@pytest.mark.parametrize("raw", [b"", b"x"*19, b"x"*21, "x"*20, None, bytearray(20), 20])
def test_invalid_raw(raw):
    with pytest.raises(ValueError):
        encode_secret(raw)


@pytest.mark.parametrize("secret", [None, 123, b"A"*32, "", "A"*31, "A"*33,
    "a"*32, "0"*32, "1"*32, "8"*32, "9"*32, "A"*31+"=", "A"*31+"\n", "Ａ"*32,
    " A"*16])
def test_invalid_base32(secret):
    with pytest.raises(ValueError):
        decode_secret(secret)


@pytest.mark.parametrize("raw", [bytes(20), bytes(range(20)), b"\xff"*20])
def test_roundtrip_bytes(raw):
    assert decode_secret(encode_secret(raw)) == raw
    assert encode_secret(raw) == base64.b32encode(raw).decode("ascii")
