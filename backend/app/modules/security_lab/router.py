"""TV5 read APIs. Identity comes exclusively from a persisted full session."""
from fastapi import APIRouter, Request
from fastapi.responses import JSONResponse

from app.core.dependencies import DbSession, current_token
from app.modules.auth.router import AuthRoute, _error
from app.modules.auth.schemas import ErrorResponse, ValidationErrorResponse
from app.modules.security_lab.schemas import (
    ClockDriftResult, HistoryResponse, LabNotFoundResponse, RateLimitResult,
    ReplayResult, StatisticsResponse,
)
from app.modules.security_lab.service import (
    SecurityReadFailure, SecurityReadService, read_lab_artifact,
)

router = APIRouter(prefix="/api", tags=["Security Lab"], route_class=AuthRoute, responses={
    401: {"model": ErrorResponse},
    422: {"model": ValidationErrorResponse},
    500: {"model": ErrorResponse},
    503: {"model": ErrorResponse},
})


def _parameters(request, allowed=()):
    if any(key not in allowed or len(request.query_params.getlist(key)) != 1
           for key in request.query_params):
        raise SecurityReadFailure("VALIDATION_ERROR")


def _read(request, db, operation):
    try:
        return SecurityReadService(db).read(current_token(request), operation)
    except SecurityReadFailure as failure:
        if failure.code == "LAB_RESULT_NOT_FOUND":
            body = LabNotFoundResponse(request_id=request.state.auth_request_id)
            return JSONResponse(body.model_dump(mode="json"), status_code=404)
        return _error(request, failure.code)


@router.get("/security/history", response_model=HistoryResponse, openapi_extra={
    "parameters": [
        {"name": "limit", "in": "query", "required": False,
         "schema": {"type": "integer", "minimum": 1, "maximum": 100, "default": 20}},
        {"name": "cursor", "in": "query", "required": False,
         "schema": {"type": "string", "maxLength": 192},
         "description": "Opaque next_cursor from the previous response; scoped to current user."},
    ],
})
def history(request: Request, db: DbSession):
    def operation(user_id):
        _parameters(request, {"limit", "cursor"})
        limit = request.query_params.get("limit", "20")
        if not limit.isascii() or not limit.isdecimal() or len(limit) > 3:
            raise SecurityReadFailure("VALIDATION_ERROR")
        return SecurityReadService(db).history(user_id, limit=int(limit),
                                               cursor=request.query_params.get("cursor"))
    return _read(request, db, operation)


@router.get("/security/statistics", response_model=StatisticsResponse)
def statistics(request: Request, db: DbSession):
    def operation(user_id):
        _parameters(request)
        return SecurityReadService(db).statistics(user_id)
    return _read(request, db, operation)


def _lab(request, db, scenario):
    def operation(user_id):
        _parameters(request)
        return read_lab_artifact(scenario)
    return _read(request, db, operation)


@router.get("/lab/results/rate-limit", response_model=RateLimitResult,
            responses={404: {"model": LabNotFoundResponse}})
def rate_limit_result(request: Request, db: DbSession):
    return _lab(request, db, "rate-limit")


@router.get("/lab/results/clock-drift", response_model=ClockDriftResult,
            responses={404: {"model": LabNotFoundResponse}})
def clock_drift_result(request: Request, db: DbSession):
    return _lab(request, db, "clock-drift")


@router.get("/lab/results/replay", response_model=ReplayResult,
            responses={404: {"model": LabNotFoundResponse}})
def replay_result(request: Request, db: DbSession):
    return _lab(request, db, "replay")
