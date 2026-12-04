"""TV4 HTTP boundary. Shared AuthRoute policy; no default runtime adapter.

Activation remains gated until TV2's real OTP-login transaction and TV5's
adapter have passed integration QA. Only trusted server wiring may set the gate.
"""
from typing import Literal

from fastapi import APIRouter, Request, Response
from fastapi.responses import JSONResponse
from pydantic import BaseModel, ConfigDict

from app.core.config import settings
from app.core.dependencies import DbSession, current_token, request_context
from app.modules.auth.router import AuthRoute, Security, _clear, _error
from app.modules.auth.schemas import (ErrorResponse, RateLimitErrorResponse,
                                     RequestId, ValidationErrorResponse)
from app.modules.two_factor.schemas import (
    CancelSetupRequest, DisableRequest, EnableRequest, LifecycleResponse,
    SetupRequest, SetupResponse, StatusResponse,
)
from app.modules.two_factor.service import (
    LifecycleFailure, LifecycleSucceeded, SetupFailure, SetupSucceeded, TwoFactorService,
)

class ConflictResponse(BaseModel):
    """Provisional public lifecycle conflict contract, owner review required."""
    model_config = ConfigDict(strict=True, extra="forbid")
    code: Literal["SETUP_ALREADY_PENDING", "SETUP_NOT_PENDING", "SETUP_EXPIRED",
                  "TWO_FACTOR_ALREADY_ENABLED", "TWO_FACTOR_NOT_ENABLED"]
    message: str
    request_id: RequestId


_COMMON_RESPONSES = {
    401: {"model": ErrorResponse, "description": "Authentication or re-authentication rejected"},
    500: {"model": ErrorResponse, "description": "Internal failure"},
    503: {"model": ErrorResponse, "description": "Service unavailable or integration not ready"},
}
_POST_RESPONSES = {
    403: {"model": ErrorResponse, "description": "Origin / CSRF rejected"},
    409: {"model": ConflictResponse, "description": "Credential lifecycle conflict"},
    415: {"model": ErrorResponse, "description": "Expected application/json"},
    422: {"model": ValidationErrorResponse, "description": "Sanitized request validation error"},
}
_REAUTH_RESPONSES = {**_POST_RESPONSES, 429: {"model": RateLimitErrorResponse,
    "description": "Rate limited", "headers": {"Retry-After": {"schema": {"type": "integer", "minimum": 1}}}}}

router = APIRouter(prefix="/api/2fa", tags=["Two-factor authentication"],
                   route_class=AuthRoute, responses=_COMMON_RESPONSES)

# Proposed D09 mappings; do not expose exception messages or replay internals.
_CONFLICTS = {
    "SETUP_ALREADY_PENDING": "Đã có thiết lập 2FA đang chờ.",
    "SETUP_NOT_PENDING": "Chưa có thiết lập 2FA đang chờ.",
    "SETUP_EXPIRED": "Thiết lập 2FA đã hết hạn.",
    "TWO_FACTOR_ALREADY_ENABLED": "2FA đã được bật.",
    "TWO_FACTOR_NOT_ENABLED": "2FA chưa được bật.",
}
_SHARED_ERRORS = {
    "UNAUTHENTICATED", "INVALID_CREDENTIALS", "RATE_LIMITED", "INVALID_OTP",
    "SERVICE_UNAVAILABLE", "INTERNAL_SERVER_ERROR",
}


def _failure(request: Request, result: SetupFailure | LifecycleFailure) -> JSONResponse:
    code = result.code
    if code in {"OTP_REPLAY", "OTP_AMBIGUOUS"}:
        code = "INVALID_OTP"  # internal reasons must not reach HTTP clients
    if code in _CONFLICTS:
        body = ConflictResponse(code=code, message=_CONFLICTS[code], request_id=request.state.auth_request_id)
        return JSONResponse(body.model_dump(mode="json"), status_code=409)
    if code in _SHARED_ERRORS:
        return _error(request, code, retry_after=result.retry_after)
    return _error(request, "INTERNAL_SERVER_ERROR")


def _service(db, security=None) -> TwoFactorService:
    key = settings.TOTP_ENCRYPTION_KEY
    return TwoFactorService(db, security=security,
                            encryption_key=key.get_secret_value() if key is not None else None)


@router.post("/setup", response_model=SetupResponse, responses=_REAUTH_RESPONSES)
def setup(body: SetupRequest, request: Request, db: DbSession, security: Security):
    token = current_token(request)
    if token is None:
        return _error(request, "UNAUTHENTICATED")
    result = _service(db, security).setup(body, request_context(request), session_token=token)
    if isinstance(result, SetupSucceeded):
        return result.response
    return _failure(request, result)


@router.post("/enable", response_model=LifecycleResponse, responses=_REAUTH_RESPONSES)
def enable(body: EnableRequest, request: Request, response: Response, db: DbSession, security: Security):
    token = current_token(request)
    if token is None:
        return _error(request, "UNAUTHENTICATED")
    # Do not activate credentials while TV2 still has a 503 OTP login endpoint.
    # Not a client flag, environment switch, or automatic adapter detection.
    if getattr(request.app.state, "two_factor_activation_ready", False) is not True:
        return _error(request, "SERVICE_UNAVAILABLE")
    result = _service(db, security).enable(body, request_context(request), session_token=token)
    if isinstance(result, LifecycleSucceeded):
        _clear(request, response)  # service has committed revocations
        return result.response
    return _failure(request, result)


@router.get("/status", response_model=StatusResponse)
def status(request: Request, db: DbSession):
    token = current_token(request)
    if token is None:
        return _error(request, "UNAUTHENTICATED")
    result = _service(db).status(session_token=token)
    if isinstance(result, StatusResponse):
        return result
    return _failure(request, result)


@router.post("/cancel-setup", response_model=LifecycleResponse, responses=_POST_RESPONSES)
def cancel_setup(body: CancelSetupRequest, request: Request, db: DbSession, security: Security):
    token = current_token(request)
    if token is None:
        return _error(request, "UNAUTHENTICATED")
    result = _service(db, security).cancel_setup(body, request_context(request), session_token=token)
    if isinstance(result, LifecycleSucceeded):
        return result.response
    return _failure(request, result)


@router.post("/disable", response_model=LifecycleResponse, responses=_REAUTH_RESPONSES)
def disable(body: DisableRequest, request: Request, response: Response, db: DbSession, security: Security):
    token = current_token(request)
    if token is None:
        return _error(request, "UNAUTHENTICATED")
    result = _service(db, security).disable(body, request_context(request), session_token=token)
    if isinstance(result, LifecycleSucceeded):
        _clear(request, response)
        return result.response
    return _failure(request, result)
