"""TV4 Sprint 04: provisional Setup DTOs, no public route yet."""
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, SecretStr, field_validator


class SetupRequest(BaseModel):
    model_config = ConfigDict(strict=True, extra="forbid", hide_input_in_errors=True)
    password: SecretStr

    @field_validator("password")
    @classmethod
    def check_password(cls, value: SecretStr) -> SecretStr:
        # Same re-auth limits as TV2 LoginRequest; preserve the exact value.
        if not 1 <= len(value.get_secret_value()) <= 128:
            raise ValueError("Password must contain 1 to 128 characters")
        return value


class SetupResponse(BaseModel):
    """Sensitive one-time response. Do not log or persist this model."""
    model_config = ConfigDict(strict=True, extra="forbid", frozen=True, hide_input_in_errors=True)
    status: Literal["PENDING"] = "PENDING"
    qr_code: str = Field(repr=False, min_length=23)
    algorithm: Literal["SHA1"] = "SHA1"
    digits: Literal[6] = 6
    period: Literal[30] = 30
    expires_in: int = Field(ge=1, le=300)

    @field_validator("qr_code")
    @classmethod
    def check_qr(cls, value: str) -> str:
        if not value.startswith("data:image/png;base64,"):
            raise ValueError("expected a PNG data URL")
        return value


class EnableRequest(SetupRequest):
    """Re-authenticate and confirm the pending credential using an ASCII OTP."""
    otp: str = Field(repr=False, min_length=6, max_length=6)

    @field_validator("otp")
    @classmethod
    def check_otp(cls, value: str) -> str:
        if not value.isascii() or not value.isdecimal():
            raise ValueError("OTP must contain exactly 6 ASCII digits")
        return value


class DisableRequest(EnableRequest):
    """Disable using password and a new OTP from a TOTP session."""


class CancelSetupRequest(BaseModel):
    model_config = ConfigDict(strict=True, extra="forbid", hide_input_in_errors=True)


class StatusResponse(BaseModel):
    model_config = ConfigDict(strict=True, extra="forbid", frozen=True)
    status: Literal["DISABLED", "PENDING", "ENABLED"]
    enabled: bool

    @field_validator("enabled")
    @classmethod
    def check_enabled(cls, value: bool, info) -> bool:
        if "status" in info.data and value != (info.data["status"] == "ENABLED"):
            raise ValueError("inconsistent credential state")
        return value


class LifecycleResponse(StatusResponse):
    """Proposed success DTO. Enable/Disable revoke sessions; login again."""
    reauthentication_required: bool
