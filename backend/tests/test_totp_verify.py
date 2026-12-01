"""Unique-step matching, ambiguity rejection, windows and strict OTP format."""
import pytest
from app.modules.totp import generate_hotp, match_totp_step, verify_totp

KEY = b'12345678901234567890'


@pytest.mark.parametrize('delta,window,expected', [(d,w,abs(d)<=w) for d in range(-3,4) for w in range(3)])
def test_window(delta, window, expected):
    step = 10 + delta
    otp = generate_hotp(KEY, step)
    assert match_totp_step(KEY, otp, 300, window=window) == (step if expected else None)
    assert verify_totp(KEY, otp, 300, window=window) is expected


def test_step_zero():
    assert match_totp_step(KEY, '755224', 0, window=2) == 0
    assert verify_totp(KEY, '755224', 0, window=2) is True


def test_upper_bound():
    step = 2**64-1
    assert match_totp_step(KEY, generate_hotp(KEY, step), step*30, window=2) == step


@pytest.mark.parametrize('otp', [None, 755224, b'755224', '', '75522', '0755224', '755224 ', ' 755224', '75522\n', '７５５２２４', '٧٥٥٢٢٤', '75522a', '000000'])
def test_invalid_or_wrong_otp(otp):
    assert match_totp_step(KEY, otp, 0) is None
    assert not verify_totp(KEY, otp, 0)


@pytest.mark.parametrize('window', [-1, 3, 1000, True, False, 1.0, '1', None])
def test_invalid_window(window):
    with pytest.raises(ValueError):
        match_totp_step(KEY, '755224', 0, window=window)


def test_ambiguity_scans_all_candidates(monkeypatch):
    checked = []
    def fake_hotp(secret, counter, digits, algorithm):
        checked.append(counter)
        return '123456' if counter in (9,10) else '654321'
    monkeypatch.setattr('app.modules.totp.totp.generate_hotp', fake_hotp)
    assert match_totp_step(KEY, '123456', 300, window=1) is None
    assert checked == [9,10,11]
    assert verify_totp(KEY, '123456', 300, window=1) is False


def test_clock_sampled_once(monkeypatch):
    calls = []
    def now():
        calls.append(1)
        return 30
    monkeypatch.setattr('app.modules.totp.totp.time.time', now)
    assert match_totp_step(KEY, '287082', window=1) == 1
    assert calls == [1]


def test_default_window_is_zero():
    assert match_totp_step(KEY, '755224', 30) is None


def test_8_digit_leading_zero():
    assert match_totp_step(KEY, '07081804', 1111111109, digits=8) == 37037036


@pytest.mark.parametrize('algorithm,key,otp', [('sha256', b'12345678901234567890123456789012', '46119246'), ('sha512', b'1234567890123456789012345678901234567890123456789012345678901234', '90693936')])
def test_verify_rfc_algorithms(algorithm,key,otp):
    assert match_totp_step(key, otp, 59, digits=8, algorithm=algorithm) == 1


def test_invalid_configuration_does_not_become_wrong_otp():
    with pytest.raises(ValueError):
        match_totp_step(b'', '', 0)


def test_core_is_stateless_not_replay_protection():
    assert match_totp_step(KEY, '755224', 0) == 0
    assert match_totp_step(KEY, '755224', 0) == 0
