import base64
from io import BytesIO

import pytest
from PIL import Image
import qrcode

from app.modules.qrcode.qr_generator import generate_qr_data_url, generate_qr_png
from app.modules.qrcode.uri_builder import build_otpauth_uri
from app.modules.two_factor.secret_manager import encode_secret

URI = build_otpauth_uri(encode_secret(b"12345678901234567890"), "demo_user")


def test_png_valid():
    data = generate_qr_png(URI)
    assert data.startswith(b"\x89PNG\r\n\x1a\n")
    with Image.open(BytesIO(data)) as image:
        assert image.format == "PNG"
        image.verify()
    with Image.open(BytesIO(data)) as image:
        assert image.width == image.height
        assert image.width % 8 == 0
        gray = image.convert("L")
        assert gray.getpixel((0, 0)) == 255
        assert gray.getextrema() == (0, 255)
        assert gray.crop((0, 0, image.width, 32)).getextrema() == (255, 255)


def test_matrix_contains_exact_uri(monkeypatch):
    captured = []
    original = qrcode.QRCode.add_data
    def spy(self, data, *args, **kwargs):
        captured.append(data)
        return original(self, data, *args, **kwargs)
    monkeypatch.setattr(qrcode.QRCode, "add_data", spy)
    generate_qr_png(URI)
    assert captured == [URI]


def test_data_url():
    prefix, payload = generate_qr_data_url(URI).split(",", 1)
    assert prefix == "data:image/png;base64"
    assert base64.b64decode(payload, validate=True) == generate_qr_png(URI)


@pytest.mark.parametrize("uri", [None, 123, "", "https://example.com/", "otpauth://hotp/test",
    URI+"#x", URI+"&secret=AAAA", URI.replace("SHA1", "SHA256"), URI.replace("period=30", "period=60"),
    URI.replace("digits=6", "digits=8"), URI.replace("issuer=SecureAuth", "issuer=Other"),
    URI.replace("SecureAuth:demo_user", "Other:demo_user"), URI.replace("secret=", "x="),
    URI.replace("demo_user", "%FF"), URI+"\n", "A"*4097])
def test_reject_noncanonical_uri(uri):
    with pytest.raises(ValueError):
        generate_qr_png(uri)
