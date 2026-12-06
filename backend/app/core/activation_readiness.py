
"""Server-owned activation readiness policy.

Technical readiness does not imply activation approval.
Never generate, persist or expose security key material here.
"""

from __future__ import annotations

import base64
import binascii
import hmac
from dataclasses import dataclass

from cryptography.fernet import Fernet

from app.modules.security_lab.defenses.rate_limiter import (
    decode_identifier_key,
)


@dataclass(frozen=True, slots=True)
class ActivationReadiness:
    """Non-sensitive activation readiness result."""

    encryption_key_valid: bool
    identifier_key_valid: bool
    key_material_separated: bool
    adapter_ready: bool
    activation_approved: bool = False

    @property
    def configuration_ready(self) -> bool:
        return (
            self.encryption_key_valid is True
            and self.identifier_key_valid is True
            and self.key_material_separated is True
        )

    @property
    def technical_ready(self) -> bool:
        return (
            self.configuration_ready
            and self.adapter_ready is True
        )

    @property
    def activation_ready(self) -> bool:
        return (
            self.technical_ready
            and self.activation_approved is True
        )


def _decode_encryption_key(
    value: str | None,
) -> bytes | None:
    """Validate canonical Fernet key encoding."""

    if not isinstance(value, str):
        return None

    try:
        encoded = value.encode("ascii")

        if len(encoded) != 44:
            return None

        raw = base64.b64decode(
            encoded,
            altchars=b"-_",
            validate=True,
        )

        if len(raw) != 32:
            return None

        if base64.urlsafe_b64encode(raw) != encoded:
            return None

        Fernet(encoded)

        return raw

    except (
        ValueError,
        TypeError,
        UnicodeError,
        binascii.Error,
    ):
        return None


def _decode_hmac_key(
    value: str | None,
) -> bytes | None:
    """Reuse the existing TV5 key validator."""

    if not isinstance(value, str):
        return None

    try:
        return decode_identifier_key(value)
    except (ValueError, TypeError):
        return None


def evaluate_activation_readiness(
    *,
    encryption_key: str | None,
    identifier_key: str | None,
    adapter_ready: bool,
    activation_approved: bool = False,
) -> ActivationReadiness:
    """Evaluate trusted server configuration.

    Approval must come exclusively from trusted server wiring.
    Never populate it from request data or client input.
    """

    encryption_material = _decode_encryption_key(
        encryption_key
    )

    identifier_material = _decode_hmac_key(
        identifier_key
    )

    separated = (
        encryption_material is not None
        and identifier_material is not None
        and not hmac.compare_digest(
            encryption_material,
            identifier_material,
        )
    )

    return ActivationReadiness(
        encryption_key_valid=encryption_material is not None,
        identifier_key_valid=identifier_material is not None,
        key_material_separated=separated,
        adapter_ready=adapter_ready is True,
        activation_approved=activation_approved is True,
    )
