"""TV4: in-memory PNG only. No public files or external QR service."""
from __future__ import annotations

import base64
from io import BytesIO
from urllib.parse import parse_qs, unquote, urlsplit

import qrcode  # external package, not app.modules.qrcode
from qrcode.constants import ERROR_CORRECT_M

from app.modules.qrcode.uri_builder import ISSUER, build_otpauth_uri


def _validate_uri(uri: str) -> None:
    """Only accept the canonical URI produced by our trusted builder."""
    if not isinstance(uri, str) or len(uri) > 4096:
        raise ValueError("invalid OTPAuth URI")
    try:
        parts = urlsplit(uri)
        if parts.scheme != "otpauth" or parts.netloc != "totp" or parts.fragment:
            raise ValueError
        issuer, account = parts.path[1:].split(":", 1)
        if issuer != ISSUER:
            raise ValueError
        query = parse_qs(parts.query, strict_parsing=True, max_num_fields=5)
        secret = query["secret"][0]
        if build_otpauth_uri(secret, unquote(account, errors="strict")) != uri:
            raise ValueError
    except (ValueError, KeyError, IndexError, UnicodeError):
        raise ValueError("invalid OTPAuth URI") from None


def generate_qr_png(uri: str) -> bytes:
    """Return a scannable monochrome PNG with a four-module quiet zone."""
    _validate_uri(uri)
    qr = qrcode.QRCode(error_correction=ERROR_CORRECT_M, box_size=8, border=4)
    qr.add_data(uri)
    qr.make(fit=True)
    image = qr.make_image(fill_color="black", back_color="white")
    with BytesIO() as output:
        image.save(output, format="PNG")
        return output.getvalue()


def generate_qr_data_url(uri: str) -> str:
    """Return data:image/png;base64 for the one-time enrollment response."""
    return "data:image/png;base64," + base64.b64encode(generate_qr_png(uri)).decode("ascii")
