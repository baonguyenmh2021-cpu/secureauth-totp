"""TV2 registration and password login orchestration.

The service owns a fresh request-scoped transaction. A production TV5 adapter
must be supplied by trusted server wiring; there is no default allow adapter.
No HTTP endpoint, cookie handling or OTP verification is implemented here.
"""
from dataclasses import dataclass, field
from ipaddress import ip_address
from typing import Literal, Protocol
from uuid import UUID

from sqlalchemy.exc import IntegrityError, SQLAlchemyError
from sqlalchemy.orm import Session

from app.core.security import hash_password, verify_dummy_password, verify_password
from app.modules.auth.challenge_service import (
    ChallengeService, IssuedChallenge, lock_user_and_credential,
)
from app.modules.auth.repository import UserRepository
from app.modules.auth.schemas import (
    CurrentUserResponse, ErrorCode, LoginRequest, RegisterRequest, RegisterResponse,
)
from app.modules.auth.session_service import IssuedSession, SessionService


@dataclass(frozen=True, slots=True)
class RequestContext:
    """Server-generated UUID and trusted client IP, not arbitrary HTTP headers."""
    request_id: UUID
    ip_address: str

    def __post_init__(self) -> None:
        if not isinstance(self.request_id, UUID):
            raise ValueError("Expected a server-generated request UUID")
        if not isinstance(self.ip_address, str) or "%" in self.ip_address:
            raise ValueError("Expected an unscoped client IP address")
        object.__setattr__(self, "ip_address", str(ip_address(self.ip_address)))


@dataclass(frozen=True, slots=True)
class PasswordGate:
    allowed: bool
    retry_after: int | None = None

    def __post_init__(self) -> None:
        if type(self.allowed) is not bool:
            raise ValueError("Invalid rate limit decision")
        if self.allowed:
            if self.retry_after is not None:
                raise ValueError("Allowed decision must not specify retry_after")
        elif type(self.retry_after) is not int or self.retry_after < 1:
            raise ValueError("Blocked decision requires positive retry_after")


class AuthSecurityPort(Protocol):
    """Proposed TV5 adapter contract; all operations use the given Session.

    check_password locks identifier/IP keys in fixed order and checks both,
    including nonexistent usernames. Keep locks until commit; never commit,
    rollback, close or switch sessions. record_password applies the policy and
    writes exactly one PASSWORD attempt per request. SUCCESS resets only the
    permitted account counter, never IP/OTP by default. record_event writes
    mandatory sanitized audit events. Exceptions must propagate to fail closed.
    Never store passwords, raw tokens or plaintext identifier in log records.
    """
    def check_password(self, db: Session, *, username: str,
                       context: RequestContext) -> PasswordGate: ...

    def record_password(self, db: Session, *, username: str,
                        user_id: int | None, context: RequestContext,
                        outcome: Literal["SUCCESS", "FAILED", "BLOCKED"]) -> None: ...

    def record_event(self, db: Session, *, user_id: int | None,
                     context: RequestContext, event_type: str,
                     outcome: Literal["SUCCESS", "FAILED", "BLOCKED", "INFO"],
                     reason: str | None = None) -> None: ...


@dataclass(frozen=True, slots=True)
class AuthFailure:
    code: ErrorCode
    retry_after: int | None = None


@dataclass(frozen=True, slots=True)
class Registered:
    user: RegisterResponse


@dataclass(frozen=True, slots=True)
class PasswordAuthenticated:
    user: CurrentUserResponse
    session: IssuedSession = field(repr=False)


@dataclass(frozen=True, slots=True)
class OTPRequired:
    challenge: IssuedChallenge = field(repr=False)


RegisterResult = Registered | AuthFailure
PasswordLoginResult = PasswordAuthenticated | OTPRequired | AuthFailure


class AuthService:
    def __init__(self, db: Session, security: AuthSecurityPort | None = None) -> None:
        self._db = db
        self._security = security
        self._users = UserRepository(db)

    def register(self, request: RegisterRequest, context: RequestContext) -> RegisterResult:
        """Register a normal account, never enroll TOTP or issue a session."""
        if self._security is None or self._db.in_transaction():
            return AuthFailure("SERVICE_UNAVAILABLE")
        try:
            with self._db.begin():
                try:
                    # A savepoint lets a uniqueness race fail without losing
                    # the surrounding transaction and mandatory failure audit.
                    with self._db.begin_nested():
                        user = self._users.create(
                            username=request.username, email=str(request.email),
                            password_hash=hash_password(request.password.get_secret_value()),
                        )
                except IntegrityError as exc:
                    diag = getattr(exc.orig, "diag", None)
                    if (getattr(exc.orig, "sqlstate", None) != "23505" or
                        getattr(diag, "constraint_name", None) not in
                            {"users_username_key", "users_email_key"}):
                        raise
                    self._security.record_event(self._db, user_id=None, context=context,
                        event_type="REGISTER_FAILED", outcome="FAILED", reason="ACCOUNT_CONFLICT")
                    result: RegisterResult = AuthFailure("ACCOUNT_CONFLICT")
                else:
                    self._security.record_event(self._db, user_id=user.id, context=context,
                        event_type="REGISTER_SUCCESS", outcome="SUCCESS")
                    result = Registered(RegisterResponse(id=str(user.id), username=user.username,
                                                         email=user.email))
                self._db.flush()
            return result  # commit succeeded
        except SQLAlchemyError:
            return AuthFailure("SERVICE_UNAVAILABLE")
        except Exception:
            # Do not expose exception strings (SQL/driver errors can contain values).
            return AuthFailure("INTERNAL_SERVER_ERROR")

    def login(self, request: LoginRequest, context: RequestContext, *,
              current_session_token: str | None = None) -> PasswordLoginResult:
        """Return a typed result only after commit, including business failures.

        The HTTP adapter must pass the actual current session cookie if present.
        It must never serialize IssuedSession into JSON. No public route yet.
        """
        if self._security is None or self._db.in_transaction():
            return AuthFailure("SERVICE_UNAVAILABLE")
        try:
            with self._db.begin():
                result = self._login_in_transaction(request, context, current_session_token)
                self._db.flush()
            return result  # failed attempts also commit; no token before commit
        except SQLAlchemyError:
            return AuthFailure("SERVICE_UNAVAILABLE")
        except Exception:
            return AuthFailure("INTERNAL_SERVER_ERROR")

    def _login_in_transaction(self, request: LoginRequest, context: RequestContext,
                              current_session_token: str | None) -> PasswordLoginResult:
        security = self._security
        assert security is not None
        db = self._db
        sessions = SessionService(db)
        if current_session_token is not None and sessions.resolve(current_session_token) is not None:
            return AuthFailure("ALREADY_AUTHENTICATED")
        # Rate-limit keys first; lock User only after both limiter checks.
        gate = security.check_password(db, username=request.username, context=context)
        if not isinstance(gate, PasswordGate):
            raise RuntimeError("Invalid security adapter response")
        if not gate.allowed:
            security.record_password(db, username=request.username, user_id=None,
                                     context=context, outcome="BLOCKED")
            security.record_event(db, user_id=None, context=context,
                event_type="PASSWORD_BLOCKED", outcome="BLOCKED", reason="RATE_LIMITED")
            return AuthFailure("RATE_LIMITED", gate.retry_after)
        user = self._users.lock_by_username(request.username)
        password = request.password.get_secret_value()
        if user is None:
            verify_dummy_password(password)
            valid = False
        else:
            valid = verify_password(password, user.password_hash)
        if not valid:
            user_id = None if user is None else user.id
            security.record_password(db, username=request.username, user_id=user_id,
                                     context=context, outcome="FAILED")
            security.record_event(db, user_id=user_id, context=context,
                event_type="PASSWORD_FAILED", outcome="FAILED", reason="INVALID_CREDENTIALS")
            return AuthFailure("INVALID_CREDENTIALS")
        assert user is not None
        credential = lock_user_and_credential(db, user.id)
        security.record_password(db, username=request.username, user_id=user.id,
                                 context=context, outcome="SUCCESS")
        security.record_event(db, user_id=user.id, context=context,
                              event_type="PASSWORD_SUCCESS", outcome="SUCCESS")
        if credential is not None and credential.status == "ENABLED":
            challenge = ChallengeService(db).issue(user.id)
            security.record_event(db, user_id=user.id, context=context,
                                  event_type="OTP_CHALLENGE_ISSUED", outcome="INFO")
            return OTPRequired(challenge)
        issued = sessions.issue_password_session(user.id)
        public = CurrentUserResponse(id=str(user.id), username=user.username, email=user.email,
                                     role=user.role, two_factor_enabled=False, auth_level="PASSWORD")
        security.record_event(db, user_id=user.id, context=context,
                              event_type="LOGIN_SUCCESS", outcome="SUCCESS")
        return PasswordAuthenticated(public, issued)
