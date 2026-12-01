
"""
Unit tests for SecureAuth-TOTP authentication schemas.

Coverage:
- Request validation and normalization.
- Strict data types and extra field rejection.
- Authentication success response contracts.
- Standardized error response contracts.
- Discriminated login response union.

These tests do not require PostgreSQL, FastAPI server,
Frontend, or external authentication services.
"""

from uuid import uuid4

import pytest
from pydantic import TypeAdapter, ValidationError

from app.modules.auth.schemas import (
    RegisterRequest,
    LoginRequest,
    VerifyOTPRequest,
    LogoutRequest,
    RegisterResponse,
    CurrentUserResponse,
    AuthenticatedResponse,
    OTPRequiredResponse,
    ErrorResponse,
    FieldError,
    ValidationErrorResponse,
    RateLimitErrorResponse,
    LoginResponse,
)


# ============================================================
# 1. Shared Test Data
# ============================================================

VALID_USERNAME = "student01"
VALID_EMAIL = "student@example.com"
VALID_PASSWORD = "SecureAuth-Test-Password-2026"
VALID_OTP = "048219"
VALID_CHALLENGE = "A" * 43


@pytest.fixture
def register_data():
    return {
        "username": VALID_USERNAME,
        "email": VALID_EMAIL,
        "password": VALID_PASSWORD,
    }


@pytest.fixture
def login_data():
    return {
        "username": VALID_USERNAME,
        "password": VALID_PASSWORD,
    }


@pytest.fixture
def otp_data():
    return {
        "challenge_id": VALID_CHALLENGE,
        "otp": VALID_OTP,
    }


@pytest.fixture
def user_data():
    return {
        "id": "1",
        "username": VALID_USERNAME,
        "email": VALID_EMAIL,
        "role": "user",
        "two_factor_enabled": False,
        "auth_level": "PASSWORD",
    }


@pytest.fixture
def authenticated_data(user_data):
    return {
        "status": "AUTHENTICATED",
        "two_factor_required": False,
        "user": user_data,
    }


@pytest.fixture
def otp_required_data():
    return {
        "status": "OTP_REQUIRED",
        "two_factor_required": True,
        "challenge_id": VALID_CHALLENGE,
        "expires_in": 120,
    }


@pytest.fixture
def error_data():
    return {
        "code": "INVALID_CREDENTIALS",
        "message": "Invalid credentials.",
        "request_id": str(uuid4()),
    }


@pytest.fixture
def field_error_data():
    return {
        "field": "otp",
        "code": "INVALID_LENGTH",
        "message": "OTP must contain 6 digits.",
    }


@pytest.fixture
def rate_limit_data(error_data):
    return {
        **error_data,
        "code": "RATE_LIMITED",
        "retry_after": 45,
    }


# ============================================================
# 2. RegisterRequest Tests
# ============================================================

def test_register_accepts_valid_data(register_data):
    result = RegisterRequest.model_validate(register_data)

    assert result.username == VALID_USERNAME
    assert result.email == VALID_EMAIL
    assert result.password.get_secret_value() == VALID_PASSWORD


def test_register_normalizes_username(register_data):
    register_data["username"] = "  Student_01  "

    result = RegisterRequest.model_validate(register_data)

    assert result.username == "student_01"


def test_register_normalizes_email(register_data):
    register_data["email"] = "  Student@Example.COM  "

    result = RegisterRequest.model_validate(register_data)

    assert result.email == "student@example.com"


def test_register_preserves_password_whitespace(register_data):
    password = "  SecureAuth-Test-Password  "
    register_data["password"] = password

    result = RegisterRequest.model_validate(register_data)

    assert result.password.get_secret_value() == password


def test_register_accepts_unicode_password(register_data):
    password = "Mat khau tieng Viet: Tiếng Việt"
    register_data["password"] = password

    result = RegisterRequest.model_validate(register_data)

    assert result.password.get_secret_value() == password


@pytest.mark.parametrize("username", [
    "abc",
    "a" * 50,
    "USER_123",
    "123",
])
def test_register_accepts_valid_username(
    register_data,
    username,
):
    register_data["username"] = username

    result = RegisterRequest.model_validate(register_data)

    assert result.username == username.lower()


@pytest.mark.parametrize("username", [
    "",
    "ab",
    "a" * 51,
    "student name",
    "student-name",
    "student@example.com",
    "nguyễn",
    "１２３",
    123,
    None,
])
def test_register_rejects_invalid_username(
    register_data,
    username,
):
    register_data["username"] = username

    with pytest.raises(ValidationError):
        RegisterRequest.model_validate(register_data)


@pytest.mark.parametrize("email", [
    "",
    "student",
    "student@",
    "@example.com",
    "student.example.com",
    "Student <student@example.com>",
    "a" * 250 + "@example.com",
    123,
    None,
])
def test_register_rejects_invalid_email(
    register_data,
    email,
):
    register_data["email"] = email

    with pytest.raises(ValidationError):
        RegisterRequest.model_validate(register_data)


@pytest.mark.parametrize("length", [15, 128])
def test_register_accepts_password_boundaries(
    register_data,
    length,
):
    register_data["password"] = "a" * length

    result = RegisterRequest.model_validate(register_data)

    assert len(result.password.get_secret_value()) == length


@pytest.mark.parametrize("password", [
    "",
    "a" * 14,
    "a" * 129,
    123456789,
    True,
    None,
])
def test_register_rejects_invalid_password(
    register_data,
    password,
):
    register_data["password"] = password

    with pytest.raises(ValidationError):
        RegisterRequest.model_validate(register_data)


@pytest.mark.parametrize("field", [
    "username",
    "email",
    "password",
])
def test_register_rejects_missing_required_field(
    register_data,
    field,
):
    register_data.pop(field)

    with pytest.raises(ValidationError):
        RegisterRequest.model_validate(register_data)


@pytest.mark.parametrize("field,value", [
    ("role", "admin"),
    ("confirm_password", VALID_PASSWORD),
    ("id", "100"),
    ("two_factor_enabled", True),
    ("password_hash", "fake-hash"),
])
def test_register_rejects_extra_fields(
    register_data,
    field,
    value,
):
    register_data[field] = value

    with pytest.raises(ValidationError):
        RegisterRequest.model_validate(register_data)


def test_register_password_is_masked_in_repr(register_data):
    result = RegisterRequest.model_validate(register_data)

    assert VALID_PASSWORD not in repr(result)


# ============================================================
# 3. LoginRequest Tests
# ============================================================

def test_login_accepts_valid_data(login_data):
    result = LoginRequest.model_validate(login_data)

    assert result.username == VALID_USERNAME
    assert result.password.get_secret_value() == VALID_PASSWORD


def test_login_normalizes_username(login_data):
    login_data["username"] = "  Student_01  "

    result = LoginRequest.model_validate(login_data)

    assert result.username == "student_01"


def test_login_preserves_password(login_data):
    password = "  Case-Sensitive-Password  "
    login_data["password"] = password

    result = LoginRequest.model_validate(login_data)

    assert result.password.get_secret_value() == password


@pytest.mark.parametrize("length", [1, 14, 15, 128])
def test_login_accepts_password_boundaries(
    login_data,
    length,
):
    login_data["password"] = "a" * length

    result = LoginRequest.model_validate(login_data)

    assert len(result.password.get_secret_value()) == length


@pytest.mark.parametrize("password", [
    "",
    "a" * 129,
    123,
    True,
    None,
])
def test_login_rejects_invalid_password(
    login_data,
    password,
):
    login_data["password"] = password

    with pytest.raises(ValidationError):
        LoginRequest.model_validate(login_data)


@pytest.mark.parametrize("username", [
    "",
    "ab",
    "student-name",
    "nguyễn",
    123,
])
def test_login_rejects_invalid_username(
    login_data,
    username,
):
    login_data["username"] = username

    with pytest.raises(ValidationError):
        LoginRequest.model_validate(login_data)


def test_login_rejects_extra_fields(login_data):
    login_data["role"] = "admin"

    with pytest.raises(ValidationError):
        LoginRequest.model_validate(login_data)


# ============================================================
# 4. VerifyOTPRequest Tests
# ============================================================

def test_verify_otp_preserves_leading_zero(otp_data):
    result = VerifyOTPRequest.model_validate(otp_data)

    assert result.otp == "048219"
    assert result.challenge_id == VALID_CHALLENGE


@pytest.mark.parametrize("otp", [
    "000000",
    "123456",
    "999999",
])
def test_verify_otp_accepts_six_ascii_digits(
    otp_data,
    otp,
):
    otp_data["otp"] = otp

    result = VerifyOTPRequest.model_validate(otp_data)

    assert result.otp == otp


@pytest.mark.parametrize("otp", [
    "",
    "12345",
    "1234567",
    "12a456",
    "123456 ",
    " 123456",
    "１２３４５６",
    "١٢٣٤٥٦",
    123456,
    True,
    None,
])
def test_verify_otp_rejects_invalid_values(
    otp_data,
    otp,
):
    otp_data["otp"] = otp

    with pytest.raises(ValidationError):
        VerifyOTPRequest.model_validate(otp_data)


@pytest.mark.parametrize("challenge", [
    "",
    "A" * 42,
    "A" * 44,
    "A" * 42 + "=",
    "A" * 42 + "+",
    "A" * 42 + "/",
    "A" * 42 + " ",
    123,
    None,
])
def test_verify_otp_rejects_invalid_challenge(
    otp_data,
    challenge,
):
    otp_data["challenge_id"] = challenge

    with pytest.raises(ValidationError):
        VerifyOTPRequest.model_validate(otp_data)


def test_verify_otp_rejects_extra_fields(otp_data):
    otp_data["user_id"] = "1"

    with pytest.raises(ValidationError):
        VerifyOTPRequest.model_validate(otp_data)


# ============================================================
# 5. LogoutRequest Tests
# ============================================================

def test_logout_accepts_empty_object():
    result = LogoutRequest.model_validate({})

    assert result.model_dump() == {}


@pytest.mark.parametrize("payload", [
    {"user_id": "1"},
    {"logout_all": True},
    {"session_token": "fake-token"},
    [],
    None,
])
def test_logout_rejects_invalid_payload(payload):
    with pytest.raises(ValidationError):
        LogoutRequest.model_validate(payload)


# ============================================================
# 6. RegisterResponse Tests
# ============================================================

def test_register_response_contains_only_public_fields():
    result = RegisterResponse(
        id="1",
        username=VALID_USERNAME,
        email=VALID_EMAIL,
    )

    assert set(result.model_dump()) == {
        "id",
        "username",
        "email",
    }


@pytest.mark.parametrize("user_id", [
    "1",
    "123",
    "9223372036854775807",
])
def test_register_response_accepts_decimal_string_id(
    user_id,
):
    result = RegisterResponse(
        id=user_id,
        username=VALID_USERNAME,
        email=VALID_EMAIL,
    )

    assert result.id == user_id


@pytest.mark.parametrize("user_id", [
    "",
    "0",
    "-1",
    "001",
    "abc",
    1,
    None,
])
def test_register_response_rejects_invalid_id(user_id):
    with pytest.raises(ValidationError):
        RegisterResponse(
            id=user_id,
            username=VALID_USERNAME,
            email=VALID_EMAIL,
        )


def test_register_response_rejects_password_hash():
    with pytest.raises(ValidationError):
        RegisterResponse.model_validate({
            "id": "1",
            "username": VALID_USERNAME,
            "email": VALID_EMAIL,
            "password_hash": "fake-hash",
        })


# ============================================================
# 7. CurrentUserResponse Tests
# ============================================================

def test_current_user_response_contains_public_fields(
    user_data,
):
    result = CurrentUserResponse.model_validate(user_data)

    assert set(result.model_dump()) == {
        "id",
        "username",
        "email",
        "role",
        "two_factor_enabled",
        "auth_level",
    }


@pytest.mark.parametrize("role", ["user", "admin"])
def test_current_user_accepts_valid_role(user_data, role):
    user_data["role"] = role

    result = CurrentUserResponse.model_validate(user_data)

    assert result.role == role


@pytest.mark.parametrize("role", [
    "guest",
    "superadmin",
    "ADMIN",
    None,
])
def test_current_user_rejects_invalid_role(user_data, role):
    user_data["role"] = role

    with pytest.raises(ValidationError):
        CurrentUserResponse.model_validate(user_data)


@pytest.mark.parametrize("level", [
    "GUEST",
    "OTP_PENDING",
    "ADMIN",
    None,
])
def test_current_user_rejects_invalid_auth_level(
    user_data,
    level,
):
    user_data["auth_level"] = level

    with pytest.raises(ValidationError):
        CurrentUserResponse.model_validate(user_data)


@pytest.mark.parametrize("enabled", [
    0,
    1,
    "true",
    "false",
    None,
])
def test_current_user_requires_boolean(user_data, enabled):
    user_data["two_factor_enabled"] = enabled

    with pytest.raises(ValidationError):
        CurrentUserResponse.model_validate(user_data)


# ============================================================
# 8. AuthenticatedResponse Tests
# ============================================================

def test_authenticated_password_response(
    authenticated_data,
):
    result = AuthenticatedResponse.model_validate(
        authenticated_data
    )

    assert result.status == "AUTHENTICATED"
    assert result.two_factor_required is False
    assert result.user.auth_level == "PASSWORD"


def test_authenticated_totp_response(authenticated_data):
    authenticated_data["user"]["two_factor_enabled"] = True
    authenticated_data["user"]["auth_level"] = "TOTP"

    result = AuthenticatedResponse.model_validate(
        authenticated_data
    )

    assert result.user.two_factor_enabled is True
    assert result.user.auth_level == "TOTP"


@pytest.mark.parametrize("value", [
    True,
    0,
    1,
    "false",
    None,
])
def test_authenticated_requires_literal_false(
    authenticated_data,
    value,
):
    authenticated_data["two_factor_required"] = value

    with pytest.raises(ValidationError):
        AuthenticatedResponse.model_validate(
            authenticated_data
        )


def test_authenticated_rejects_session_token(
    authenticated_data,
):
    authenticated_data["session_token"] = "fake-token"

    with pytest.raises(ValidationError):
        AuthenticatedResponse.model_validate(
            authenticated_data
        )


def test_authenticated_rejects_nested_password_hash(
    authenticated_data,
):
    authenticated_data["user"]["password_hash"] = "fake-hash"

    with pytest.raises(ValidationError):
        AuthenticatedResponse.model_validate(
            authenticated_data
        )


# ============================================================
# 9. OTPRequiredResponse Tests
# ============================================================

def test_otp_required_response(otp_required_data):
    result = OTPRequiredResponse.model_validate(
        otp_required_data
    )

    assert result.status == "OTP_REQUIRED"
    assert result.two_factor_required is True
    assert result.expires_in == 120

    assert set(result.model_dump()) == {
        "status",
        "two_factor_required",
        "challenge_id",
        "expires_in",
    }


@pytest.mark.parametrize("ttl", [1, 60, 120])
def test_otp_required_accepts_valid_ttl(
    otp_required_data,
    ttl,
):
    otp_required_data["expires_in"] = ttl

    result = OTPRequiredResponse.model_validate(
        otp_required_data
    )

    assert result.expires_in == ttl


@pytest.mark.parametrize("ttl", [
    -1,
    0,
    121,
    "120",
    120.5,
    True,
    None,
])
def test_otp_required_rejects_invalid_ttl(
    otp_required_data,
    ttl,
):
    otp_required_data["expires_in"] = ttl

    with pytest.raises(ValidationError):
        OTPRequiredResponse.model_validate(
            otp_required_data
        )


@pytest.mark.parametrize("value", [
    False,
    1,
    0,
    "true",
    None,
])
def test_otp_required_requires_literal_true(
    otp_required_data,
    value,
):
    otp_required_data["two_factor_required"] = value

    with pytest.raises(ValidationError):
        OTPRequiredResponse.model_validate(
            otp_required_data
        )


def test_otp_required_rejects_invalid_challenge(
    otp_required_data,
):
    otp_required_data["challenge_id"] = "invalid-token"

    with pytest.raises(ValidationError):
        OTPRequiredResponse.model_validate(
            otp_required_data
        )


def test_otp_required_rejects_user_data(
    otp_required_data,
    user_data,
):
    otp_required_data["user"] = user_data

    with pytest.raises(ValidationError):
        OTPRequiredResponse.model_validate(
            otp_required_data
        )


# ============================================================
# 10. ErrorResponse Tests
# ============================================================

def test_error_response_contract(error_data):
    result = ErrorResponse.model_validate(error_data)

    assert result.code == "INVALID_CREDENTIALS"

    assert set(result.model_dump()) == {
        "code",
        "message",
        "request_id",
    }


def test_error_response_rejects_unknown_code(error_data):
    error_data["code"] = "UNKNOWN_ERROR"

    with pytest.raises(ValidationError):
        ErrorResponse.model_validate(error_data)


@pytest.mark.parametrize("request_id", [
    "",
    "123",
    "not-a-uuid",
    "z50e8400-e29b-41d4-a716-446655440000",
    123,
    None,
])
def test_error_response_rejects_invalid_request_id(
    error_data,
    request_id,
):
    error_data["request_id"] = request_id

    with pytest.raises(ValidationError):
        ErrorResponse.model_validate(error_data)


def test_error_response_rejects_empty_message(error_data):
    error_data["message"] = ""

    with pytest.raises(ValidationError):
        ErrorResponse.model_validate(error_data)


@pytest.mark.parametrize("field", [
    "password",
    "otp",
    "stack_trace",
    "input",
    "session_token",
])
def test_error_response_rejects_extra_fields(
    error_data,
    field,
):
    error_data[field] = "synthetic-test-value"

    with pytest.raises(ValidationError):
        ErrorResponse.model_validate(error_data)


# ============================================================
# 11. FieldError Tests
# ============================================================

def test_field_error_contract(field_error_data):
    result = FieldError.model_validate(field_error_data)

    assert result.field == "otp"
    assert result.code == "INVALID_LENGTH"

    assert set(result.model_dump()) == {
        "field",
        "code",
        "message",
    }


@pytest.mark.parametrize("field", [
    "username",
    "email",
    "password",
    "challenge_id",
    "otp",
    "body",
])
def test_field_error_accepts_allowlisted_fields(
    field_error_data,
    field,
):
    field_error_data["field"] = field

    result = FieldError.model_validate(field_error_data)

    assert result.field == field


@pytest.mark.parametrize("field", [
    "role",
    "unknown_field",
    "password_hash",
    "session_token",
    "",
    None,
])
def test_field_error_rejects_unknown_fields(
    field_error_data,
    field,
):
    field_error_data["field"] = field

    with pytest.raises(ValidationError):
        FieldError.model_validate(field_error_data)


def test_field_error_rejects_unknown_code(field_error_data):
    field_error_data["code"] = "UNKNOWN_FIELD_ERROR"

    with pytest.raises(ValidationError):
        FieldError.model_validate(field_error_data)


def test_field_error_rejects_raw_input(field_error_data):
    field_error_data["input"] = VALID_OTP

    with pytest.raises(ValidationError):
        FieldError.model_validate(field_error_data)


# ============================================================
# 12. ValidationErrorResponse Tests
# ============================================================

def test_validation_error_response(
    error_data,
    field_error_data,
):
    error_data["code"] = "VALIDATION_ERROR"
    error_data["errors"] = [field_error_data]

    result = ValidationErrorResponse.model_validate(
        error_data
    )

    assert result.code == "VALIDATION_ERROR"
    assert len(result.errors) == 1
    assert result.errors[0].field == "otp"


def test_validation_error_rejects_empty_error_list(
    error_data,
):
    error_data["code"] = "VALIDATION_ERROR"
    error_data["errors"] = []

    with pytest.raises(ValidationError):
        ValidationErrorResponse.model_validate(error_data)


def test_validation_error_rejects_wrong_error_code(
    error_data,
    field_error_data,
):
    error_data["errors"] = [field_error_data]

    with pytest.raises(ValidationError):
        ValidationErrorResponse.model_validate(error_data)


def test_validation_error_rejects_raw_nested_input(
    error_data,
    field_error_data,
):
    error_data["code"] = "VALIDATION_ERROR"
    field_error_data["input"] = VALID_OTP
    error_data["errors"] = [field_error_data]

    with pytest.raises(ValidationError):
        ValidationErrorResponse.model_validate(error_data)


# ============================================================
# 13. RateLimitErrorResponse Tests
# ============================================================

def test_rate_limit_error_response(rate_limit_data):
    result = RateLimitErrorResponse.model_validate(
        rate_limit_data
    )

    assert result.code == "RATE_LIMITED"
    assert result.retry_after == 45


@pytest.mark.parametrize("retry_after", [1, 45, 60, 120])
def test_rate_limit_accepts_positive_seconds(
    rate_limit_data,
    retry_after,
):
    rate_limit_data["retry_after"] = retry_after

    result = RateLimitErrorResponse.model_validate(
        rate_limit_data
    )

    assert result.retry_after == retry_after


@pytest.mark.parametrize("retry_after", [
    -1,
    0,
    "45",
    45.5,
    True,
    None,
])
def test_rate_limit_rejects_invalid_seconds(
    rate_limit_data,
    retry_after,
):
    rate_limit_data["retry_after"] = retry_after

    with pytest.raises(ValidationError):
        RateLimitErrorResponse.model_validate(
            rate_limit_data
        )


def test_rate_limit_rejects_wrong_code(rate_limit_data):
    rate_limit_data["code"] = "INVALID_CREDENTIALS"

    with pytest.raises(ValidationError):
        RateLimitErrorResponse.model_validate(
            rate_limit_data
        )


# ============================================================
# 14. Discriminated LoginResponse Union Tests
# ============================================================

def test_login_union_authenticated(authenticated_data):
    adapter = TypeAdapter(LoginResponse)

    result = adapter.validate_python(authenticated_data)

    assert isinstance(result, AuthenticatedResponse)


def test_login_union_otp_required(otp_required_data):
    adapter = TypeAdapter(LoginResponse)

    result = adapter.validate_python(otp_required_data)

    assert isinstance(result, OTPRequiredResponse)


@pytest.mark.parametrize("status", [
    "SUCCESS",
    "FAILED",
    "UNKNOWN",
    None,
])
def test_login_union_rejects_unknown_status(
    authenticated_data,
    status,
):
    adapter = TypeAdapter(LoginResponse)
    authenticated_data["status"] = status

    with pytest.raises(ValidationError):
        adapter.validate_python(authenticated_data)


def test_login_union_rejects_missing_status(
    authenticated_data,
):
    adapter = TypeAdapter(LoginResponse)
    authenticated_data.pop("status")

    with pytest.raises(ValidationError):
        adapter.validate_python(authenticated_data)


def test_login_union_rejects_conflicting_boolean(
    authenticated_data,
):
    adapter = TypeAdapter(LoginResponse)
    authenticated_data["two_factor_required"] = True

    with pytest.raises(ValidationError):
        adapter.validate_python(authenticated_data)


def test_login_union_rejects_mixed_response(
    authenticated_data,
):
    adapter = TypeAdapter(LoginResponse)

    authenticated_data["challenge_id"] = VALID_CHALLENGE
    authenticated_data["expires_in"] = 120

    with pytest.raises(ValidationError):
        adapter.validate_python(authenticated_data)


def test_login_union_has_status_discriminator():
    adapter = TypeAdapter(LoginResponse)
    schema = adapter.json_schema()

    assert schema["discriminator"]["propertyName"] == "status"

    assert set(
        schema["discriminator"]["mapping"]
    ) == {
        "AUTHENTICATED",
        "OTP_REQUIRED",
    }


# ============================================================
# 15. JSON Validation Tests
# ============================================================

def test_register_accepts_valid_json():
    payload = (
        '{"username":"Student01",'
        '"email":"student@example.com",'
        '"password":"SecureAuth-Test-Password-2026"}'
    )

    result = RegisterRequest.model_validate_json(payload)

    assert result.username == "student01"


def test_verify_otp_rejects_json_integer():
    payload = (
        '{"challenge_id":"' + VALID_CHALLENGE + '",'
        '"otp":123456}'
    )

    with pytest.raises(ValidationError):
        VerifyOTPRequest.model_validate_json(payload)


def test_logout_accepts_empty_json():
    result = LogoutRequest.model_validate_json("{}")

    assert result.model_dump() == {}


def test_register_rejects_malformed_json():
    with pytest.raises(ValidationError):
        RegisterRequest.model_validate_json(
            '{"username":'
        )
