from urllib.parse import parse_qs, unquote, urlsplit

import pytest

from app.modules.qrcode.uri_builder import build_otpauth_uri
from app.modules.two_factor.secret_manager import encode_secret
from app.modules.totp import generate_totp
from app.modules.two_factor.secret_manager import decode_secret

SECRET = encode_secret(b"12345678901234567890")


def test_website_profile():
    uri = build_otpauth_uri(SECRET, "demo_user")
    assert uri == (f"otpauth://totp/SecureAuth:demo_user?secret={SECRET}"
                   "&issuer=SecureAuth&algorithm=SHA1&digits=6&period=30")


@pytest.mark.parametrize("account", ["demo_user", "demo@example.com", "a b", "Thanh Việt", "a/b?c#d&e=1", "a%3Ab"])
def test_account_roundtrip(account):
    parts = urlsplit(build_otpauth_uri(SECRET, account))
    assert parts.scheme == "otpauth" and parts.netloc == "totp"
    assert not parts.fragment
    issuer, label = parts.path[1:].split(":", 1)
    assert issuer == "SecureAuth"
    assert unquote(label) == account
    assert parse_qs(parts.query) == {"secret":[SECRET], "issuer":["SecureAuth"],
                                    "algorithm":["SHA1"], "digits":["6"], "period":["30"]}


@pytest.mark.parametrize("account", [None, 123, "", " ", " a", "a ", "a:b", "a\nb", "a\x00b", "a\u202eb", "\ud800", "a"*255, "ệ"*85])
def test_invalid_account(account):
    with pytest.raises(ValueError):
        build_otpauth_uri(SECRET, account)


@pytest.mark.parametrize("bad", ["", "A"*31, "a"*32, None])
def test_invalid_secret(bad):
    with pytest.raises(ValueError):
        build_otpauth_uri(bad, "demo_user")


def test_profile_matches_tv1():
    query = parse_qs(urlsplit(build_otpauth_uri(SECRET, "demo_user")).query)
    assert generate_totp(decode_secret(query["secret"][0]), timestamp=59,
        period=int(query["period"][0]), digits=int(query["digits"][0]),
        algorithm=query["algorithm"][0].lower()) == "287082"
