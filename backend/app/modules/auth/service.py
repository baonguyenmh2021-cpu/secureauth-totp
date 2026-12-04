"""TV2 registration and password login orchestration.

The service owns a fresh request-scoped transaction. A production TV5 adapter
must be supplied by trusted server wiring; there is no default allow adapter.
OTP login uses TV4 in the same transaction. No cookie handling here.
"""
from dataclasses import dataclass, field
from ipaddress import ip_address
from typing import Literal, Protocol, cast
from uuid import UUID

from sqlalchemy.exc import IntegrityError, SQLAlchemyError
from sqlalchemy.orm import Session

from app.core.security import hash_password, verify_dummy_password, verify_password
from app.modules.auth.challenge_service import (
    ChallengeService, IssuedChallenge, lock_user_and_credential,
    ChallengeExpired, consume_verified_challenge,
)
from app.modules.auth.repository import UserRepository
from app.modules.auth.schemas import (
    CurrentUserResponse, ErrorCode, LoginRequest, RegisterRequest, RegisterResponse, VerifyOTPRequest,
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


class LoginOtpSecurityPort(AuthSecurityPort, Protocol):
    """TV5 Group A-C contract (b4a3c52). Admission precedes User locks.

    Unknown challenge uses IP-only admission and record_invalid_challenge.
    Known owner uses account + IP throughout, even for expired/revoked tokens.
    Never change admitted keys or expose the raw challenge to the adapter.
    All operations share the caller transaction; the adapter never commits.
    """
    def check_otp(self, db: Session, *, user_id: int | None,
                  context: RequestContext) -> PasswordGate: ...

    def record_otp(self, db: Session, *, user_id: int,
                   context: RequestContext, scope: Literal["OTP"],
                   outcome: Literal["SUCCESS", "FAILED", "BLOCKED"]) -> None: ...

    def record_invalid_challenge(self, db: Session, *, context: RequestContext,
                                 outcome: Literal["FAILED", "BLOCKED"]) -> None: ...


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


@dataclass(frozen=True, slots=True)
class TOTPAuthenticated:
    user: CurrentUserResponse
    session: IssuedSession = field(repr=False)


VerifyLoginResult = TOTPAuthenticated | AuthFailure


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
                    with self._db.begin_nested():
                        user = self._users.create(
                            username=request.username,
                            email=str(request.email),
                            password_hash=hash_password(
                                request.password.get_secret_value()
                            ),
                        )
                except IntegrityError as exc:
                    diag = getattr(exc.orig, "diag", None)
                    if (
                        getattr(exc.orig, "sqlstate", None) != "23505"
                        or getattr(diag, "constraint_name", None)
                        not in {"users_username_key", "users_email_key"}
                    ):
                        raise

                    self._security.record_event(
                        self._db,
                        user_id=None,
                        context=context,
                        event_type="REGISTER_FAILED",
                        outcome="FAILED",
                        reason="ACCOUNT_CONFLICT",
                    )
                    result: RegisterResult = AuthFailure("ACCOUNT_CONFLICT")
                else:
                    self._security.record_event(
                        self._db,
                        user_id=user.id,
                        context=context,
                        event_type="REGISTER_SUCCESS",
                        outcome="SUCCESS",
                    )
                    result = Registered(
                        RegisterResponse(
                            id=str(user.id),
                            username=user.username,
                            email=user.email,
                        )
                    )

                self._db.flush()

            return result

        except SQLAlchemyError as exc:
            orig = getattr(exc, "orig", None)
            diag = getattr(orig, "diag", None)

            print(
                "[REGISTER SQL ERROR]",
                "exception_type=", type(exc).__name__,
                "original_type=", type(orig).__name__ if orig else None,
                "sqlstate=", getattr(orig, "sqlstate", None),
                "constraint=", getattr(diag, "constraint_name", None),
                "table=", getattr(diag, "table_name", None),
                "column=", getattr(diag, "column_name", None),
                flush=True,
            )
            return AuthFailure("SERVICE_UNAVAILABLE")

        except Exception:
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


    def verify_otp(self, request: VerifyOTPRequest, context: RequestContext, *,
                   encryption_key: str | bytes | None,
                   current_session_token: str | None = None) -> VerifyLoginResult:
        """Own the transaction. All expected failures commit attempt/audit.

        No runtime test adapter. No success cookie until commit. Local imports
        avoid a cycle: TV4 imports RequestContext and AuthSecurityPort here.
        """
        from app.modules.two_factor.encryption import SecretEncryptionError
        if self._db.in_transaction():
            return AuthFailure("SERVICE_UNAVAILABLE")
        if not isinstance(request, VerifyOTPRequest) or not isinstance(context, RequestContext):
            return AuthFailure("INTERNAL_SERVER_ERROR")
        try:
            with self._db.begin():
                if (current_session_token is not None
                    and SessionService(self._db).resolve(current_session_token) is not None):
                    return AuthFailure("ALREADY_AUTHENTICATED")
                if (encryption_key is None or self._security is None
                    or not callable(getattr(self._security, "check_otp", None))
                    or not callable(getattr(self._security, "record_otp", None))
                    or not callable(getattr(self._security, "record_invalid_challenge", None))):
                    return AuthFailure("SERVICE_UNAVAILABLE")
                result = self._verify_otp_in_transaction(request, context, encryption_key)
                self._db.flush()
            return result
        except (SQLAlchemyError, SecretEncryptionError, _OtpAdmissionLost):
            return AuthFailure("SERVICE_UNAVAILABLE")
        except Exception:
            return AuthFailure("INTERNAL_SERVER_ERROR")

    def _verify_otp_in_transaction(self, request, context, encryption_key) -> VerifyLoginResult:
        from app.modules.two_factor.service import TwoFactorService
        from app.modules.two_factor.replay_protection import LoginOtpResult
        db = self._db
        security = cast(LoginOtpSecurityPort, self._security)
        challenges = ChallengeService(db)
        # Read only to identify limiter keys. Never authorize from this lookup.
        user_id = challenges.find_user_id(request.challenge_id)
        gate = security.check_otp(db, user_id=user_id, context=context)
        if not isinstance(gate, PasswordGate):
            raise RuntimeError("invalid OTP security gate")

        def reject(code, reason=None, *, blocked=False, retry=None):
            outcome = "BLOCKED" if blocked else "FAILED"
            if user_id is None:
                security.record_invalid_challenge(db, context=context, outcome=outcome)
            else:
                security.record_otp(db, user_id=user_id, context=context,
                                    scope="OTP", outcome=outcome)
            if user_id is None or code == "INVALID_CHALLENGE":
                event_type = "CHALLENGE_REJECTED"
            elif blocked:
                event_type = "OTP_BLOCKED"
            elif reason == "OTP_REPLAY":
                event_type = "OTP_REPLAY_REJECTED"
            else:
                event_type = "OTP_VERIFICATION_FAILED"
            security.record_event(db, user_id=user_id, context=context,
                event_type=event_type, outcome=outcome, reason=reason or code)
            return AuthFailure(code, retry)

        # Lock the known owner even on a blocked request, before inserting FK
        # evidence. The limiter admission stays unchanged for the transaction.
        user = None
        if user_id is not None:
            user = self._users.lock_by_id(user_id)
            if user is None:
                # Account disappeared after the non-authorizing lookup. Do not
                # switch to IP-only admission or insert a stale FK. Roll back.
                raise _OtpAdmissionLost
        if not gate.allowed:
            return reject("RATE_LIMITED", blocked=True, retry=gate.retry_after)
        if user_id is None:
            return reject("INVALID_CHALLENGE")
        assert user is not None
        # Credential and Challenge locks remain outside the success savepoint.
        challenge = challenges.lock_active(request.challenge_id, user_id=user_id)
        if challenge is None:
            return reject("INVALID_CHALLENGE")
        try:
            with db.begin_nested():
                verified = TwoFactorService(db, encryption_key=encryption_key).verify_login_otp(
                    user_id=user_id, challenge_token=request.challenge_id, otp=request.otp)
                if not isinstance(verified, LoginOtpResult):
                    raise RuntimeError("invalid TV4 result")
                if verified.status != "VERIFIED":
                    raise _OtpRejected(verified.status)
                consume_verified_challenge(db, challenge)
                issued = SessionService(db).issue_totp_session(user_id=user_id, challenge=challenge)
                public = CurrentUserResponse(id=str(user.id), username=user.username,
                    email=user.email, role=user.role, two_factor_enabled=True, auth_level="TOTP")
                security.record_otp(db, user_id=user_id, context=context, scope="OTP", outcome="SUCCESS")
                security.record_event(db, user_id=user_id, context=context,
                                      event_type="LOGIN_SUCCESS", outcome="SUCCESS")
                db.flush()
        except ChallengeExpired:
            return reject("INVALID_CHALLENGE")
        except _OtpRejected as exc:
            if exc.status == "INVALID_CHALLENGE":
                return reject("INVALID_CHALLENGE")
            if exc.status in {"INVALID_OTP", "AMBIGUOUS", "REPLAY"}:
                return reject("INVALID_OTP", "OTP_REPLAY" if exc.status == "REPLAY" else "INVALID_OTP")
            raise RuntimeError("unknown TV4 result") from None
        return TOTPAuthenticated(public, issued)


class _OtpRejected(RuntimeError):
    def __init__(self, status: str):
        self.status = status


class _OtpAdmissionLost(RuntimeError):
    """Known owner disappeared after limiter admission; roll back root transaction."""