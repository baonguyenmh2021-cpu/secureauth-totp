
"""
Authentication request and response schemas.

This module defines validation rules and API contracts
for SecureAuth-TOTP authentication.

Responsibilities:
- Validate authentication request data.
- Normalize usernames and email addresses.
- Preserve passwords and OTP values.
- Define authentication success responses.
- Define standardized error responses.
- Define discriminated login response types.

This module does not access the database or perform
password and OTP verification.
"""

import re
from typing import Annotated, Literal

from pydantic import (
    BaseModel,
    ConfigDict,
    EmailStr,
    Field,
    SecretStr,
    field_validator,
)


# ============================================================
# 1. Shared Schema Configuration
# ============================================================

SCHEMA_CONFIG = ConfigDict(
    strict=True,
    extra="forbid",
)


# ============================================================
# 2. Validation Constants
# ============================================================

USERNAME_MIN_LENGTH = 3
USERNAME_MAX_LENGTH = 50

EMAIL_MAX_LENGTH = 254

REGISTER_PASSWORD_MIN_LENGTH = 15
LOGIN_PASSWORD_MIN_LENGTH = 1
PASSWORD_MAX_LENGTH = 128

OTP_LENGTH = 6
CHALLENGE_TOKEN_LENGTH = 43
CHALLENGE_TTL_SECONDS = 120


USERNAME_PATTERN = re.compile(r"[A-Za-z0-9_]+")

OTP_PATTERN = re.compile(
    rf"[0-9]{{{OTP_LENGTH}}}"
)

CHALLENGE_TOKEN_PATTERN = re.compile(
    rf"[A-Za-z0-9_-]{{{CHALLENGE_TOKEN_LENGTH}}}"
)


# ============================================================
# 3. Username Validation
# ============================================================

def normalize_username(value: str) -> str:
    """Validate and normalize a username."""

    if not isinstance(value, str):
        raise ValueError("Username must be a string")

    username = value.strip()

    if not (
        USERNAME_MIN_LENGTH
        <= len(username)
        <= USERNAME_MAX_LENGTH
    ):
        raise ValueError(
            "Username must contain 3 to 50 characters"
        )

    if not USERNAME_PATTERN.fullmatch(username):
        raise ValueError(
            "Username contains invalid characters"
        )

    return username.lower()


# ============================================================
# 4. Email Validation Helpers
# ============================================================

def prepare_email(value: str) -> str:
    """Prepare a plain email address for EmailStr validation."""

    if not isinstance(value, str):
        raise ValueError("Email must be a string")

    email = value.strip()

    if "<" in email or ">" in email:
        raise ValueError(
            "Email must be a plain email address"
        )

    if len(email) > EMAIL_MAX_LENGTH:
        raise ValueError(
            "Email exceeds maximum length"
        )

    return email


def normalize_email(value: str) -> str:
    """Normalize an email after EmailStr validation."""

    email = value.lower()

    if len(email) > EMAIL_MAX_LENGTH:
        raise ValueError(
            "Email exceeds maximum length"
        )

    return email


# ============================================================
# 5. Password Validation
# ============================================================

def validate_register_password(
    value: SecretStr,
) -> SecretStr:
    """Validate the registration password length."""

    password = value.get_secret_value()

    if not (
        REGISTER_PASSWORD_MIN_LENGTH
        <= len(password)
        <= PASSWORD_MAX_LENGTH
    ):
        raise ValueError(
            "Password must contain 15 to 128 characters"
        )

    return value


def validate_login_password(
    value: SecretStr,
) -> SecretStr:
    """Validate the login password length."""

    password = value.get_secret_value()

    if not (
        LOGIN_PASSWORD_MIN_LENGTH
        <= len(password)
        <= PASSWORD_MAX_LENGTH
    ):
        raise ValueError(
            "Password must contain 1 to 128 characters"
        )

    return value


# ============================================================
# 6. OTP Validation
# ============================================================

def validate_otp(value: str) -> str:
    """Validate a six-digit ASCII OTP."""

    if not isinstance(value, str):
        raise ValueError("OTP must be a string")

    if not OTP_PATTERN.fullmatch(value):
        raise ValueError(
            "OTP must contain exactly 6 ASCII digits"
        )

    return value


# ============================================================
# 7. Challenge Token Validation
# ============================================================

def validate_challenge_token(value: str) -> str:
    """Validate the challenge token format."""

    if not isinstance(value, str):
        raise ValueError(
            "Challenge token must be a string"
        )

    if not CHALLENGE_TOKEN_PATTERN.fullmatch(value):
        raise ValueError(
            "Invalid challenge token format"
        )

    return value


# ============================================================
# 8. Authentication Request Schemas
# ============================================================

# SCH-AUTH-01
class RegisterRequest(BaseModel):
    """Request data for account registration."""

    model_config = SCHEMA_CONFIG

    username: str
    email: EmailStr
    password: SecretStr

    @field_validator("username")
    @classmethod
    def check_username(cls, value: str) -> str:
        return normalize_username(value)

    @field_validator("email", mode="before")
    @classmethod
    def check_email_input(cls, value: str) -> str:
        return prepare_email(value)

    @field_validator("email", mode="after")
    @classmethod
    def check_normalized_email(cls, value: str) -> str:
        return normalize_email(value)

    @field_validator("password")
    @classmethod
    def check_password(
        cls,
        value: SecretStr,
    ) -> SecretStr:
        return validate_register_password(value)


# SCH-AUTH-02
class LoginRequest(BaseModel):
    """Request data for password authentication."""

    model_config = SCHEMA_CONFIG

    username: str
    password: SecretStr

    @field_validator("username")
    @classmethod
    def check_username(cls, value: str) -> str:
        return normalize_username(value)

    @field_validator("password")
    @classmethod
    def check_password(
        cls,
        value: SecretStr,
    ) -> SecretStr:
        return validate_login_password(value)


# SCH-AUTH-03
class VerifyOTPRequest(BaseModel):
    """Request data for the second authentication factor."""

    model_config = SCHEMA_CONFIG

    challenge_id: str
    otp: str

    @field_validator("challenge_id")
    @classmethod
    def check_challenge_id(cls, value: str) -> str:
        return validate_challenge_token(value)

    @field_validator("otp")
    @classmethod
    def check_otp(cls, value: str) -> str:
        return validate_otp(value)


# SCH-AUTH-04
class LogoutRequest(BaseModel):
    """Logout requires an empty JSON object."""

    model_config = SCHEMA_CONFIG


# ============================================================
# 9. Shared Response Types
# ============================================================

UserId = Annotated[
    str,
    Field(
        pattern=r"^[1-9][0-9]*$"
    ),
]

UserRole = Literal[
    "user",
    "admin",
]

AuthLevel = Literal[
    "PASSWORD",
    "TOTP",
]


# ============================================================
# 10. Authentication Success Response Schemas
# ============================================================

# SCH-AUTH-05
class RegisterResponse(BaseModel):
    """Response returned after successful registration."""

    model_config = SCHEMA_CONFIG

    id: UserId
    username: str
    email: str


# SCH-AUTH-06
class CurrentUserResponse(RegisterResponse):
    """Public information about an authenticated user."""

    role: UserRole
    two_factor_enabled: bool
    auth_level: AuthLevel


# SCH-AUTH-07
class AuthenticatedResponse(BaseModel):
    """Response returned after completing authentication."""

    model_config = SCHEMA_CONFIG

    status: Literal["AUTHENTICATED"]
    two_factor_required: Literal[False]
    user: CurrentUserResponse

    @field_validator(
        "two_factor_required",
        mode="before",
    )
    @classmethod
    def check_two_factor_required(
        cls,
        value: bool,
    ) -> bool:
        if value is not False:
            raise ValueError(
                "Authenticated response requires false"
            )

        return value


# SCH-AUTH-08
class OTPRequiredResponse(BaseModel):
    """Response returned when login OTP is required."""

    model_config = SCHEMA_CONFIG

    status: Literal["OTP_REQUIRED"]
    two_factor_required: Literal[True]

    challenge_id: str

    expires_in: Annotated[
        int,
        Field(
            ge=1,
            le=CHALLENGE_TTL_SECONDS,
        ),
    ]

    @field_validator(
        "two_factor_required",
        mode="before",
    )
    @classmethod
    def check_two_factor_required(
        cls,
        value: bool,
    ) -> bool:
        if value is not True:
            raise ValueError(
                "OTP required response requires true"
            )

        return value

    @field_validator("challenge_id")
    @classmethod
    def check_challenge_id(cls, value: str) -> str:
        return validate_challenge_token(value)


# ============================================================
# 11. Shared Error Types
# ============================================================

ErrorCode = Literal[
    "INVALID_CREDENTIALS",
    "INVALID_OTP",
    "INVALID_CHALLENGE",
    "UNAUTHENTICATED",
    "CSRF_REJECTED",
    "FORBIDDEN",
    "ACCOUNT_CONFLICT",
    "ALREADY_AUTHENTICATED",
    "UNSUPPORTED_MEDIA_TYPE",
    "VALIDATION_ERROR",
    "RATE_LIMITED",
    "INTERNAL_SERVER_ERROR",
    "SERVICE_UNAVAILABLE",
]


FieldErrorCode = Literal[
    "REQUIRED",
    "INVALID_TYPE",
    "INVALID_LENGTH",
    "INVALID_FORMAT",
    "EXTRA_FIELD",
    "INVALID_JSON",
    "INVALID_VALUE",
]


ErrorField = Literal[
    "username",
    "email",
    "password",
    "challenge_id",
    "otp",
    "body",
]


RequestId = Annotated[
    str,
    Field(
        min_length=36,
        max_length=36,
        pattern=(
            r"^[0-9a-f]{8}-"
            r"[0-9a-f]{4}-"
            r"[0-9a-f]{4}-"
            r"[0-9a-f]{4}-"
            r"[0-9a-f]{12}$"
        ),
    ),
]


# ============================================================
# 12. Authentication Error Response Schemas
# ============================================================

# SCH-AUTH-10
class ErrorResponse(BaseModel):
    """Standard authentication error response."""

    model_config = SCHEMA_CONFIG

    code: ErrorCode

    message: Annotated[
        str,
        Field(min_length=1),
    ]

    request_id: RequestId


# SCH-AUTH-11
class FieldError(BaseModel):
    """Sanitized validation error for a request field."""

    model_config = SCHEMA_CONFIG

    field: ErrorField
    code: FieldErrorCode

    message: Annotated[
        str,
        Field(min_length=1),
    ]


# SCH-AUTH-12
class ValidationErrorResponse(ErrorResponse):
    """Response returned for HTTP 422 validation errors."""

    code: Literal["VALIDATION_ERROR"]

    errors: Annotated[
        list[FieldError],
        Field(min_length=1),
    ]


# SCH-AUTH-13
class RateLimitErrorResponse(ErrorResponse):
    """Response returned for HTTP 429 rate-limit errors."""

    code: Literal["RATE_LIMITED"]

    retry_after: Annotated[
        int,
        Field(ge=1),
    ]


# ============================================================
# 13. Discriminated Login Response Union
# ============================================================

# SCH-AUTH-09
LoginResponse = Annotated[
    AuthenticatedResponse | OTPRequiredResponse,
    Field(discriminator="status"),
]
