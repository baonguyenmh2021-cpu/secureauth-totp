"""RFC 6238 vectors and exact Unix time-step boundaries."""
import json
from pathlib import Path

import pytest
from app.modules.totp import calculate_time_step, generate_totp, generate_hotp

DATA = json.loads((Path(__file__).resolve().parents[2] / 'data/test_vectors/rfc6238_vectors.json').read_text(encoding='utf-8'))
KEY = DATA['secrets_ascii']['sha1'].encode('ascii')


@pytest.mark.parametrize('vector', DATA['vectors'], ids=lambda v: f"{v['timestamp']}-{v['algorithm']}")
def test_rfc6238(vector):
    assert generate_totp(DATA['secrets_ascii'][vector['algorithm']].encode('ascii'), vector['timestamp'], DATA['period'], DATA['digits'], DATA['t0'], vector['algorithm']) == vector['otp']


def test_rfc_vector_coverage():
    assert len(DATA['vectors']) == 18
    assert {(v['timestamp'], v['algorithm']) for v in DATA['vectors']} == {(t,a) for t in [59,1111111109,1111111111,1234567890,2000000000,20000000000] for a in ['sha1','sha256','sha512']}
    assert [len(DATA['secrets_ascii'][a]) for a in ['sha1','sha256','sha512']] == [20,32,64]


@pytest.mark.parametrize('timestamp,step', [(0,0),(29,0),(29.9999,0),(30,1),(59,1),(59.9999,1),(60,2),(20000000000,666666666),(2**64*30-1,2**64-1)])
def test_boundaries(timestamp, step):
    assert calculate_time_step(timestamp) == step
    assert generate_totp(KEY, timestamp) == generate_hotp(KEY, step)


@pytest.mark.parametrize('timestamp,period,t0,step', [(100,15,100,0),(114.9,15,100,0),(115,15,100,1),(2**53+1,1,0,2**53+1)])
def test_custom_period_and_epoch(timestamp, period, t0, step):
    assert calculate_time_step(timestamp, period, t0) == step


@pytest.mark.parametrize('timestamp', [-1, -0.01, float('nan'), float('inf'), float('-inf'), True, '30', 2**64*30])
def test_bad_timestamp(timestamp):
    with pytest.raises(ValueError):
        calculate_time_step(timestamp)


@pytest.mark.parametrize('period', [0, -1, True, 30.0, '30', None])
def test_bad_period(period):
    with pytest.raises(ValueError):
        calculate_time_step(60, period)


@pytest.mark.parametrize('t0', [-1, 61, True, 0.0, '0', None])
def test_bad_t0(t0):
    with pytest.raises(ValueError):
        calculate_time_step(60, t0=t0)


def test_default_clock(monkeypatch):
    monkeypatch.setattr('app.modules.totp.totp.time.time', lambda: 59.5)
    assert calculate_time_step() == 1
    assert generate_totp(KEY) == '287082'


@pytest.mark.parametrize('kwargs', [{'secret':b''}, {'digits':7}, {'algorithm':'md5'}])
def test_invalid_profile(kwargs):
    args = {'secret':KEY, 'timestamp':59, **kwargs}
    with pytest.raises(ValueError):
        generate_totp(**args)
