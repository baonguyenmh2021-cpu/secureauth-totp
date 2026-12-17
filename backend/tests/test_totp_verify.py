"""Unique-step matching, typed ambiguity rejection, windows and strict OTP format.

Author: TV1 - Trần Quốc Trường
"""
import pytest
from app.modules.totp import (
    TOTPMatchResult,
    TOTPMatchStatus,
    generate_hotp,
    match_totp,
    match_totp_step,
    verify_totp,
)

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


# --- Typed match_totp() / DEC-AUTH-73 / DR-05 tests (TV1 - Trần Quốc Trường) ---

SYNTHETIC_AMBIGUOUS_KEY = b"synthetic-ambiguity-test-key"
AMBIGUOUS_STEP_A = 231388
AMBIGUOUS_STEP_B = 231389
AMBIGUOUS_OTP = "626104"


@pytest.mark.parametrize("algorithm", ["sha1", "SHA1"])
def test_match_totp_typed_matched_and_no_match(algorithm):
    valid = generate_hotp(KEY, 10)
    matched = match_totp(KEY, valid, 300, digits=6, period=30, algorithm=algorithm, window=0)
    assert matched == TOTPMatchResult(status=TOTPMatchStatus.MATCHED, matched_step=10)
    assert matched.is_matched is True

    wrong = "000000" if valid != "000000" else "999999"
    missed = match_totp(KEY, wrong, 300, digits=6, period=30, algorithm=algorithm, window=0)
    assert missed == TOTPMatchResult(status=TOTPMatchStatus.NO_MATCH, matched_step=None)
    assert missed.is_matched is False


def test_match_totp_step_zero_typed_result():
    result = match_totp(KEY, "755224", 0, digits=6, period=30, algorithm="SHA1", window=1)
    assert result == TOTPMatchResult(status=TOTPMatchStatus.MATCHED, matched_step=0)
    assert result.matched_step is not None
    assert result.is_matched is True


def test_match_totp_real_cryptographic_ambiguous_collision():
    assert generate_hotp(SYNTHETIC_AMBIGUOUS_KEY, AMBIGUOUS_STEP_A, 6) == AMBIGUOUS_OTP
    assert generate_hotp(SYNTHETIC_AMBIGUOUS_KEY, AMBIGUOUS_STEP_B, 6) == AMBIGUOUS_OTP

    ts_a = AMBIGUOUS_STEP_A * 30
    assert match_totp(SYNTHETIC_AMBIGUOUS_KEY, AMBIGUOUS_OTP, ts_a, window=0) == TOTPMatchResult(
        status=TOTPMatchStatus.MATCHED, matched_step=AMBIGUOUS_STEP_A
    )
    ambiguous_w1 = match_totp(SYNTHETIC_AMBIGUOUS_KEY, AMBIGUOUS_OTP, ts_a, window=1)
    assert ambiguous_w1 == TOTPMatchResult(status=TOTPMatchStatus.AMBIGUOUS, matched_step=None)
    assert ambiguous_w1.is_matched is False
    assert match_totp_step(SYNTHETIC_AMBIGUOUS_KEY, AMBIGUOUS_OTP, ts_a, window=1) is None
    assert verify_totp(SYNTHETIC_AMBIGUOUS_KEY, AMBIGUOUS_OTP, ts_a, window=1) is False

    ambiguous_w2 = match_totp(SYNTHETIC_AMBIGUOUS_KEY, AMBIGUOUS_OTP, ts_a, window=2)
    assert ambiguous_w2 == TOTPMatchResult(status=TOTPMatchStatus.AMBIGUOUS, matched_step=None)


def test_match_totp_ambiguity_scans_all_candidates(monkeypatch):
    checked = []

    def fake_hotp(secret, counter, digits, algorithm):
        checked.append(counter)
        return "123456" if counter in (9, 10) else "654321"

    monkeypatch.setattr("app.modules.totp.totp.generate_hotp", fake_hotp)
    result = match_totp(KEY, "123456", 300, window=1)
    assert result == TOTPMatchResult(status=TOTPMatchStatus.AMBIGUOUS, matched_step=None)
    assert checked == [9, 10, 11]


@pytest.mark.parametrize("otp", ["", "75522", " 755224", "٧٥٥٢٢٤", "７５５２２４", "²²²²²²", 755224, None])
def test_match_totp_malformed_otp_returns_no_match(otp):
    assert match_totp(KEY, otp, 0, window=1) == TOTPMatchResult(
        status=TOTPMatchStatus.NO_MATCH, matched_step=None
    )


@pytest.mark.parametrize("bad_kwargs", [{"window": 3}, {"window": True}, {"algorithm": "MD5"}, {"digits": 7}])
def test_match_totp_invalid_config_raises_value_error(bad_kwargs):
    with pytest.raises(ValueError):
        match_totp(KEY, "755224", 0, **bad_kwargs)


def test_totp_match_result_invariants():
    with pytest.raises(ValueError):
        TOTPMatchResult(status=TOTPMatchStatus.MATCHED, matched_step=None)
    with pytest.raises(ValueError):
        TOTPMatchResult(status=TOTPMatchStatus.MATCHED, matched_step=-1)
    with pytest.raises(ValueError):
        TOTPMatchResult(status=TOTPMatchStatus.MATCHED, matched_step=True)
    with pytest.raises(ValueError):
        TOTPMatchResult(status=TOTPMatchStatus.NO_MATCH, matched_step=0)
    with pytest.raises(ValueError):
        TOTPMatchResult(status=TOTPMatchStatus.AMBIGUOUS, matched_step=1)


@pytest.mark.parametrize(
    "status",
    ["UNKNOWN", "MATCHED", "NO_MATCH", None, 123, True],
)
def test_totp_match_result_invalid_status(status):
    with pytest.raises(ValueError, match="Invalid TOTP match status"):
        TOTPMatchResult(status=status, matched_step=None)


@pytest.mark.parametrize("algorithm", ["sha1", "SHA1", "SHA256"])
def test_totp_step_and_verify_accept_algorithm_casing_consistently(algorithm):
    expected_step = 0 if algorithm.lower() == "sha1" else 0
    secret = KEY if algorithm.lower() == "sha1" else b"12345678901234567890123456789012"
    code = "755224" if algorithm.lower() == "sha1" else "46119246"
    digits = 6 if algorithm.lower() == "sha1" else 8
    ts = 0 if algorithm.lower() == "sha1" else 59
    step_expected = 0 if algorithm.lower() == "sha1" else 1
    result = match_totp(secret, code, ts, digits=digits, window=1, algorithm=algorithm)
    step = match_totp_step(secret, code, ts, digits=digits, window=1, algorithm=algorithm)
    verified = verify_totp(secret, code, ts, digits=digits, window=1, algorithm=algorithm)
    assert result == TOTPMatchResult(status=TOTPMatchStatus.MATCHED, matched_step=step_expected)
    assert step == step_expected
    assert verified is True


@pytest.mark.parametrize("bad_algorithm", ["md5", "MD5", "sha3_256"])
def test_totp_step_and_verify_reject_unsupported_algorithm_consistently(bad_algorithm):
    for fn in (match_totp, match_totp_step, verify_totp):
        with pytest.raises(ValueError):
            fn(KEY, "755224", 0, algorithm=bad_algorithm)
