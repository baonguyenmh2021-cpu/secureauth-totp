"""RFC 4226 and defensive input tests. Public test data only."""
import json
import hmac
from pathlib import Path

import pytest
from app.modules.totp import dynamic_truncate, generate_hotp

VECTORS = json.loads((Path(__file__).resolve().parents[2] / 'data/test_vectors/rfc4226_vectors.json').read_text(encoding='utf-8'))
KEY = VECTORS['secret_ascii'].encode('ascii')


@pytest.mark.parametrize('vector', VECTORS['vectors'], ids=lambda v: f"counter-{v['counter']}")
def test_rfc4226(vector):
    assert generate_hotp(KEY, vector['counter'], VECTORS['digits'], VECTORS['algorithm']) == vector['otp']


def test_rfc_vector_count():
    assert [v['counter'] for v in VECTORS['vectors']] == list(range(10))


def test_dynamic_truncate_rfc():
    digest = bytes.fromhex('cc93cf18508d94934c64b65d8ba7667fb7cde4b0')
    assert dynamic_truncate(digest) == 1284755224


@pytest.mark.parametrize('length', [20, 32, 64])
@pytest.mark.parametrize('offset', [0, 15])
def test_truncate_masks_sign(length, offset):
    digest = bytearray(length)
    digest[offset:offset+4] = b'\xff\xff\xff\xff'
    digest[-1] = offset
    assert dynamic_truncate(bytes(digest)) == 0x7fffffff


@pytest.mark.parametrize('digest', [None, '', b'', b'x'*19, b'x'*21, bytearray(20)])
def test_invalid_digest(digest):
    with pytest.raises(ValueError):
        dynamic_truncate(digest)


@pytest.mark.parametrize('counter', [-1, 2**64, True, False, 1.0, '0', None])
def test_invalid_counter(counter):
    with pytest.raises(ValueError):
        generate_hotp(KEY, counter)


@pytest.mark.parametrize('secret', [b'', '', 'secret', None, bytearray(b'key')])
def test_invalid_secret(secret):
    with pytest.raises(ValueError):
        generate_hotp(secret, 0)


@pytest.mark.parametrize('digits', [0, 5, 7, 9, True, 6.0, '6'])
def test_invalid_digits(digits):
    with pytest.raises(ValueError):
        generate_hotp(KEY, 0, digits)


@pytest.mark.parametrize('algorithm', ['md5', 'SHA1', 'sha-1', '', None, []])
def test_invalid_algorithm(algorithm):
    with pytest.raises(ValueError):
        generate_hotp(KEY, 0, algorithm=algorithm)


@pytest.mark.parametrize('algorithm', ['sha1', 'sha256', 'sha512'])
@pytest.mark.parametrize('counter', [0, 2**64-1])
def test_counter_bounds_and_reference(algorithm, counter):
    digest = hmac.new(KEY, counter.to_bytes(8, 'big'), algorithm).digest()
    offset = digest[-1] % 16
    value = int.from_bytes(digest[offset:offset+4], 'big') % (2**31)
    assert generate_hotp(KEY, counter, 8, algorithm) == f'{value % 100000000:08d}'


def test_leading_zero():
    assert generate_hotp(KEY, 37037036, 8) == '07081804'
    assert generate_hotp(KEY, 37037036, 6) == '081804'
