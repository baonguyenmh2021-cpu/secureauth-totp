"""TV2 HTTP boundary; OTP login uses TV4 and the trusted TV5 adapter."""
from datetime import datetime, timezone
from math import ceil
from typing import Annotated
from uuid import uuid4

from fastapi import APIRouter, Depends, Request, Response
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from fastapi.routing import APIRoute
from sqlalchemy import select
from sqlalchemy.exc import SQLAlchemyError

from app.core.config import settings
from app.core.dependencies import (
    DbSession, current_token, get_auth_policy, get_auth_security, request_context,
)
from app.database.models import TotpCredential
from app.modules.auth.schemas import (
    AuthenticatedResponse, CurrentUserResponse, ErrorResponse, FieldError,
    LoginRequest, LoginResponse, LogoutRequest, OTPRequiredResponse, RateLimitErrorResponse,
    RegisterRequest, RegisterResponse, ValidationErrorResponse, VerifyOTPRequest,
)
from app.modules.auth.service import (
    AuthFailure, AuthSecurityPort, AuthService, OTPRequired, PasswordAuthenticated, Registered, TOTPAuthenticated,
)
from app.modules.auth.session_service import SessionService

_MESSAGES = {
    "INVALID_CREDENTIALS": (401, "Tên đăng nhập hoặc mật khẩu không chính xác."),
    "INVALID_OTP": (401, "Mã xác thực không hợp lệ."),
    "INVALID_CHALLENGE": (401, "Yêu cầu xác thực không hợp lệ hoặc đã hết hạn."),
    "UNAUTHENTICATED": (401, "Vui lòng đăng nhập."),
    "FORBIDDEN": (403, "Không có quyền truy cập."),
    "CSRF_REJECTED": (403, "Yêu cầu không được phép."),
    "ACCOUNT_CONFLICT": (409, "Không thể tạo tài khoản với thông tin này."),
    "ALREADY_AUTHENTICATED": (409, "Vui lòng đăng xuất trước."),
    "UNSUPPORTED_MEDIA_TYPE": (415, "Yêu cầu phải sử dụng application/json."),
    "VALIDATION_ERROR": (422, "Dữ liệu không hợp lệ."),
    "RATE_LIMITED": (429, "Quá nhiều lần thử. Vui lòng thử lại sau."),
    "INTERNAL_SERVER_ERROR": (500, "Lỗi hệ thống."),
    "SERVICE_UNAVAILABLE": (503, "Dịch vụ tạm thời chưa sẵn sàng."),
}
_FIELDS = {"username", "email", "password", "challenge_id", "otp"}


def _error(request: Request, code: str, *, retry_after: int | None = None,
           fields: list[FieldError] | None = None) -> JSONResponse:
    status, message = _MESSAGES[code]
    values = dict(code=code, message=message, request_id=request.state.auth_request_id)
    headers = {"Cache-Control": "no-store", "X-Request-ID": request.state.auth_request_id}
    if code == "RATE_LIMITED":
        if type(retry_after) is not int or retry_after < 1:
            return _error(request, "SERVICE_UNAVAILABLE")
        body = RateLimitErrorResponse(**values, retry_after=retry_after)
        headers["Retry-After"] = str(retry_after)
    elif code == "VALIDATION_ERROR":
        body = ValidationErrorResponse(**values, errors=fields or [
            FieldError(field="body", code="INVALID_VALUE", message="Dữ liệu không hợp lệ.")])
    else:
        body = ErrorResponse(**values)
    return JSONResponse(body.model_dump(mode="json"), status_code=status, headers=headers)


def _validation_fields(exc: RequestValidationError) -> list[FieldError]:
    result = []
    for item in exc.errors():
        loc = item.get("loc", ())
        field = loc[1] if len(loc) == 2 and loc[0] == "body" and loc[1] in _FIELDS else "body"
        kind = item.get("type", "")
        code = {"missing": "REQUIRED", "extra_forbidden": "EXTRA_FIELD",
                "json_invalid": "INVALID_JSON", "string_type": "INVALID_TYPE",
                "model_attributes_type": "INVALID_TYPE", "model_type": "INVALID_TYPE",
                "string_too_short": "INVALID_LENGTH", "string_too_long": "INVALID_LENGTH",
                "string_pattern_mismatch": "INVALID_FORMAT"}.get(kind, "INVALID_VALUE")
        # Never include input, ctx, raw error messages, arbitrary field names or exception text.
        result.append(FieldError(field=field, code=code, message="Dữ liệu không hợp lệ."))
    return result


class AuthRoute(APIRoute):
    """Guard before FastAPI body parsing; sanitize authentication error envelopes."""
    def get_route_handler(self):
        original = super().get_route_handler()

        async def guarded(request: Request) -> Response:
            request.state.auth_request_id = str(uuid4())
            try:
                policy = request.state.auth_policy = get_auth_policy()
                if request.method == "POST":
                    origins = request.headers.getlist("origin")
                    guards = request.headers.getlist("x-csrf-guard")
                    if len(origins) != 1 or origins[0] not in policy.origins or guards != ["1"]:
                        return _error(request, "CSRF_REJECTED")
                    media = request.headers.getlist("content-type")
                    if len(media) != 1 or media[0].split(";", 1)[0].strip().lower() != "application/json":
                        return _error(request, "UNSUPPORTED_MEDIA_TYPE")
                # Request context is constructed after validation in each endpoint.
                response = await original(request)
            except RequestValidationError as exc:
                return _error(request, "VALIDATION_ERROR", fields=_validation_fields(exc))
            except SQLAlchemyError:
                return _error(request, "SERVICE_UNAVAILABLE")
            except Exception:
                return _error(request, "INTERNAL_SERVER_ERROR")
            response.headers["Cache-Control"] = "no-store"
            response.headers["X-Request-ID"] = request.state.auth_request_id
            return response
        return guarded


router = APIRouter(prefix="/api/auth", tags=["Authentication"], route_class=AuthRoute)
Security = Annotated[AuthSecurityPort | None, Depends(get_auth_security)]


def _failure(request: Request, failure: AuthFailure) -> JSONResponse:
    return _error(request, failure.code, retry_after=failure.retry_after)


def _active(request: Request, db: DbSession) -> bool:
    token = current_token(request)
    if token is None:
        return False
    with db.begin():
        return SessionService(db).resolve(token) is not None


def _cookie(request: Request, response: Response, token: str, expires_at: datetime) -> None:
    policy = request.state.auth_policy
    response.set_cookie(policy.cookie_name, token, expires=expires_at.astimezone(timezone.utc),
                        httponly=True, secure=policy.secure, samesite="lax", path="/")


def _clear(request: Request, response: Response) -> None:
    policy = request.state.auth_policy
    response.delete_cookie(policy.cookie_name, path="/", httponly=True,
                           secure=policy.secure, samesite="lax")


@router.post("/register", status_code=201, response_model=RegisterResponse)
def register(body: RegisterRequest, request: Request, db: DbSession, security: Security):
    context = request_context(request)
    if _active(request, db):
        return _error(request, "ALREADY_AUTHENTICATED")
    result = AuthService(db, security).register(body, context)
    if isinstance(result, Registered):
        return result.user
    return _failure(request, result)


@router.post("/login", response_model=LoginResponse)
def login(body: LoginRequest, request: Request, response: Response, db: DbSession, security: Security):
    result = AuthService(db, security).login(body, request_context(request),
                                             current_session_token=current_token(request))
    if isinstance(result, PasswordAuthenticated):
        public = AuthenticatedResponse(status="AUTHENTICATED", two_factor_required=False, user=result.user)
        _cookie(request, response, result.session.token, result.session.expires_at)
        return public
    if isinstance(result, OTPRequired):
        remaining = ceil((result.challenge.expires_at - datetime.now(timezone.utc)).total_seconds())
        if remaining < 1:
            return _error(request, "SERVICE_UNAVAILABLE")
        return OTPRequiredResponse(status="OTP_REQUIRED", two_factor_required=True,
                                   challenge_id=result.challenge.token, expires_in=min(120, remaining))
    return _failure(request, result)


@router.post("/verify-otp", response_model=AuthenticatedResponse, responses={
    401: {"model": ErrorResponse, "description": "Invalid challenge or OTP"},
    403: {"model": ErrorResponse, "description": "Origin or CSRF rejected"},
    409: {"model": ErrorResponse, "description": "Already authenticated"},
    415: {"model": ErrorResponse, "description": "Expected application/json"},
    422: {"model": ValidationErrorResponse, "description": "Sanitized validation error"},
    429: {"model": RateLimitErrorResponse, "description": "Rate limited", "headers": {
        "Retry-After": {"schema": {"type": "integer", "minimum": 1}}}},
    500: {"model": ErrorResponse, "description": "Internal error"},
    503: {"model": ErrorResponse, "description": "Service unavailable"},
})
def verify_otp(body: VerifyOTPRequest, request: Request, response: Response, db: DbSession, security: Security):
    key = settings.TOTP_ENCRYPTION_KEY
    result = AuthService(db, security).verify_otp(body, request_context(request),
        encryption_key=key.get_secret_value() if key is not None else None,
        current_session_token=current_token(request))
    if isinstance(result, TOTPAuthenticated):
        public = AuthenticatedResponse(status="AUTHENTICATED", two_factor_required=False, user=result.user)
        _cookie(request, response, result.session.token, result.session.expires_at)
        return public
    return _failure(request, result)


@router.get("/me", response_model=CurrentUserResponse)
def me(request: Request, db: DbSession):
    token = current_token(request)
    if token is None:
        return _error(request, "UNAUTHENTICATED")
    with db.begin():
        session = SessionService(db).resolve(token)
        if session is None:
            return _error(request, "UNAUTHENTICATED")
        status = db.scalar(select(TotpCredential.status).where(TotpCredential.user_id == session.user_id))
        if status not in {None, "DISABLED", "PENDING", "ENABLED"}:
            return _error(request, "SERVICE_UNAVAILABLE")
        enabled = status == "ENABLED"
        # Fail closed if the expected TV4 revocation has not yet been applied.
        if enabled != (session.auth_level == "TOTP"):
            return _error(request, "UNAUTHENTICATED")
        result = CurrentUserResponse(id=str(session.user_id), username=session.username,
            email=session.email, role=session.role, two_factor_enabled=enabled, auth_level=session.auth_level)
    return result


@router.post("/logout", status_code=204, response_class=Response)
def logout(body: LogoutRequest, request: Request, db: DbSession, security: Security):
    context = request_context(request)
    token = current_token(request)
    if token is not None:
        with db.begin():
            sessions = SessionService(db)
            session = sessions.resolve(token)
            if session is not None:
                if security is None:
                    return _error(request, "SERVICE_UNAVAILABLE")
                if sessions.revoke(token):
                    security.record_event(db, user_id=session.user_id, context=context,
                                          event_type="LOGOUT_SUCCESS", outcome="SUCCESS")
                    db.flush()
        # Cookie cleared only after the transaction succeeded.
    response = Response(status_code=204)
    _clear(request, response)
    return response
