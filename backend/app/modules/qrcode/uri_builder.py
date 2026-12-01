"""TV4: OTPAuth URI for the fixed SecureAuth website profile."""
from __future__ import annotations

import unicodedata
from urllib.parse import quote, urlencode

from app.modules.two_factor.secret_manager import decode_secret

ISSUER = "SecureAuth"
ALGORITHM = "SHA1"
DIGITS = 6
PERIOD = 30


def build_otpauth_uri(secret: str, account: str) -> str:
    """Produce an encoded label and query. Account comes from the trusted user.

    The result contains the plaintext secret and must not be logged or persisted.
    """
    decode_secret(secret)
    if (
        not isinstance(account, str) or not account or account != account.strip()
        or ":" in account or any(unicodedata.category(c).startswith("C") for c in account)
    ):
        raise ValueError("invalid OTPAuth account label")
    if len(account.encode("utf-8")) > 254:
        raise ValueError("invalid OTPAuth account label")
    label = f"{quote(ISSUER, safe='')}:{quote(account, safe='')}"
    query = urlencode({"secret": secret, "issuer": ISSUER, "algorithm": ALGORITHM,
                       "digits": DIGITS, "period": PERIOD}, quote_via=quote)
    return f"otpauth://totp/{label}?{query}"
