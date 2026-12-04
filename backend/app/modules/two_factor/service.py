"""TV4 Sprint 04–05: credential lifecycle orchestration, not HTTP endpoints.

Requires TV5's real security adapter before runtime wiring. The shared PASSWORD
limiter covers password re-auth; ENROLLMENT and OTP scopes are separate.
Never default-allow a missing adapter.
"""
from dataclasses import dataclass, field
from datetime import timedelta
from math import ceil
from typing import Literal, Protocol

from sqlalchemy import select
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

from app.core.security import verify_password
from app.database.models import AuthSession
from app.modules.auth.challenge_service import (
    AuthStateError, ChallengeService, database_now, token_digest_or_none,
)
from app.modules.auth.service import AuthSecurityPort, PasswordGate, RequestContext
from app.modules.auth.session_service import SessionService
from app.modules.qrcode.qr_generator import generate_qr_data_url
from app.modules.qrcode.uri_builder import build_otpauth_uri
from app.modules.two_factor.encryption import SecretEncryptionError, encrypt_secret, decrypt_secret
from app.modules.two_factor.repository import CredentialRepository
from app.modules.two_factor.replay_protection import LoginOtpResult, is_new_step
from app.modules.two_factor.schemas import (
    SetupRequest, SetupResponse, EnableRequest, DisableRequest, CancelSetupRequest,
    StatusResponse, LifecycleResponse,
)
from app.modules.two_factor.secret_manager import generate_secret, decode_secret
from app.modules.totp import TOTPMatchResult, TOTPMatchStatus, match_totp

ENROLLMENT_TTL = timedelta(seconds=300)  # D09 baseline, owner confirmation pending

SetupErrorCode = Literal[
    "UNAUTHENTICATED", "INVALID_CREDENTIALS", "RATE_LIMITED",
    "SETUP_ALREADY_PENDING", "TWO_FACTOR_ALREADY_ENABLED",
    "SERVICE_UNAVAILABLE", "INTERNAL_SERVER_ERROR",
]


@dataclass(frozen=True, slots=True)
class SetupFailure:
    code: SetupErrorCode
    retry_after: int | None = None


@dataclass(frozen=True, slots=True)
class SetupSucceeded:
    response: SetupResponse = field(repr=False)


SetupResult = SetupSucceeded | SetupFailure


class _ExpiredDuringSetup(RuntimeError):
    """Roll back the entire operation if expiry is detected after mutation."""


# Proposed cross-owner contract. TV5 must lock the union of PASSWORD and
# the selected OTP scope keys in one globally ordered acquisition. No runtime
# implementation is supplied here. Test doubles do not demonstrate real limiting.
OtpScope = Literal["ENROLLMENT", "OTP"]
AttemptOutcome = Literal["SUCCESS", "FAILED", "BLOCKED"]


@dataclass(frozen=True, slots=True)
class ReauthGates:
    password: PasswordGate
    otp: PasswordGate

    def __post_init__(self):
        if not isinstance(self.password, PasswordGate) or not isinstance(self.otp, PasswordGate):
            raise ValueError("invalid re-auth gates")


class LifecycleSecurityPort(AuthSecurityPort, Protocol):
    def check_reauth(self, db: Session, *, username: str, user_id: int,
                     context: RequestContext, scope: OtpScope) -> ReauthGates: ...

    def record_otp(self, db: Session, *, user_id: int, context: RequestContext,
                   scope: OtpScope, outcome: AttemptOutcome) -> None: ...


LifecycleErrorCode = Literal[
    "UNAUTHENTICATED", "INVALID_CREDENTIALS", "RATE_LIMITED", "INVALID_OTP", "OTP_REPLAY",
    "OTP_AMBIGUOUS",
    "SETUP_NOT_PENDING", "SETUP_EXPIRED", "TWO_FACTOR_ALREADY_ENABLED",
    "TWO_FACTOR_NOT_ENABLED", "SERVICE_UNAVAILABLE", "INTERNAL_SERVER_ERROR",
]


@dataclass(frozen=True, slots=True)
class LifecycleFailure:
    code: LifecycleErrorCode
    retry_after: int | None = None


@dataclass(frozen=True, slots=True)
class LifecycleSucceeded:
    response: LifecycleResponse


LifecycleResult = LifecycleSucceeded | LifecycleFailure
StatusResult = StatusResponse | LifecycleFailure


class _LateLifecycleExpiry(RuntimeError):
    def __init__(self, code: LifecycleErrorCode):
        self.code = code


class TwoFactorService:
    def __init__(self, db: Session, *, security: AuthSecurityPort | None = None,
                 encryption_key: str | bytes | None = None) -> None:
        self._db = db
        self._security = security
        self._key = encryption_key
        self._credentials = CredentialRepository(db)

    def setup(self, request: SetupRequest, context: RequestContext, *,
              session_token: str | None) -> SetupResult:
        """Use a fresh request transaction; emit QR only after successful commit.

        Caller will enforce Origin/CSRF/JSON and no-store at the HTTP boundary.
        No raw user ID from client. No session issuance, no enable, no router.
        """
        if self._security is None or self._key is None or self._db.in_transaction():
            return SetupFailure("SERVICE_UNAVAILABLE")
        if not isinstance(request, SetupRequest) or not isinstance(context, RequestContext):
            return SetupFailure("INTERNAL_SERVER_ERROR")
        digest = token_digest_or_none(session_token)
        if digest is None:
            return SetupFailure("UNAUTHENTICATED")
        try:
            with self._db.begin():
                result = self._setup(request, context, session_token, digest)
                self._db.flush()
            return result
        except _ExpiredDuringSetup:
            return SetupFailure("UNAUTHENTICATED")
        except (SQLAlchemyError, SecretEncryptionError):
            return SetupFailure("SERVICE_UNAVAILABLE")
        except Exception:
            # No raw exception text, QR, token, key or password in the result.
            return SetupFailure("INTERNAL_SERVER_ERROR")

    def _setup(self, request: SetupRequest, context: RequestContext,
               session_token: str, digest: str) -> SetupResult:
        db, security, key = self._db, self._security, self._key
        assert security is not None and key is not None
        sessions = SessionService(db)
        initial = sessions.resolve(session_token)  # read only; not final authorization
        if initial is None:
            return SetupFailure("UNAUTHENTICATED")
        # Lock order: limiter keys -> User -> Credential -> Session.
        gate = security.check_password(db, username=initial.username, context=context)
        if not isinstance(gate, PasswordGate):
            raise RuntimeError("invalid security gate")
        user, credential = self._credentials.lock_for_user(initial.user_id)
        if user is None or user.username != initial.username:
            return SetupFailure("UNAUTHENTICATED")
        locked_session = db.scalar(select(AuthSession).where(
            AuthSession.token_digest == digest,
            AuthSession.user_id == user.id,
        ).with_for_update().execution_options(populate_existing=True))
        current = sessions.resolve(session_token) if locked_session is not None else None
        if current is None or current.user_id != user.id:
            return SetupFailure("UNAUTHENTICATED")
        enabled = credential is not None and credential.status == "ENABLED"
        if (current.auth_level == "TOTP") != enabled:
            return SetupFailure("UNAUTHENTICATED")

        def audit(outcome, reason=None):
            security.record_event(db, user_id=user.id, context=context,
                event_type="TWO_FACTOR_SETUP", outcome=outcome, reason=reason)

        def password_attempt(outcome):
            security.record_password(db, username=user.username, user_id=user.id,
                                     context=context, outcome=outcome)

        if not gate.allowed:
            password_attempt("BLOCKED")
            audit("BLOCKED", "RATE_LIMITED")
            return SetupFailure("RATE_LIMITED", gate.retry_after)
        if not verify_password(request.password.get_secret_value(), user.password_hash):
            password_attempt("FAILED")
            audit("FAILED", "INVALID_CREDENTIALS")
            return SetupFailure("INVALID_CREDENTIALS")
        password_attempt("SUCCESS")
        now = database_now(db)
        if now >= current.expires_at:
            audit("FAILED", "UNAUTHENTICATED")
            return SetupFailure("UNAUTHENTICATED")
        if enabled:
            audit("FAILED", "TWO_FACTOR_ALREADY_ENABLED")
            return SetupFailure("TWO_FACTOR_ALREADY_ENABLED")
        if credential is not None and credential.status == "PENDING":
            if credential.pending_expires_at is None:
                raise RuntimeError("invalid pending state")
            if now < credential.pending_expires_at:
                audit("FAILED", "SETUP_ALREADY_PENDING")
                return SetupFailure("SETUP_ALREADY_PENDING")
        elif credential is not None and credential.status != "DISABLED":
            raise RuntimeError("invalid credential state")
        secret = generate_secret()
        ciphertext = encrypt_secret(secret, key)
        qr = generate_qr_data_url(build_otpauth_uri(secret, user.username))
        now = database_now(db)  # new clock after password verification and QR work
        if now >= current.expires_at:
            audit("FAILED", "UNAUTHENTICATED")
            return SetupFailure("UNAUTHENTICATED")
        expiry = now + ENROLLMENT_TTL
        self._credentials.store_pending(user=user, credential=credential,
                                       ciphertext=ciphertext, now=now, expires_at=expiry)
        audit("SUCCESS")
        db.flush()
        finished = database_now(db)
        if finished >= current.expires_at or finished >= expiry:
            raise _ExpiredDuringSetup
        remaining = min(300, ceil((expiry - finished).total_seconds()))
        return SetupSucceeded(SetupResponse(qr_code=qr, expires_in=remaining))

    def _locked_context(self, initial, session_token, digest, *, revoke_all=False):
        """After any limiter locks, acquire User -> Credential -> Challenge -> Session.

        Re-read authorization under locks. Never trust caller-supplied user IDs.
        All cooperating writers must use the same parent User lock convention.
        """
        user, row = self._credentials.lock_for_user(initial.user_id)
        if user is None or user.username != initial.username:
            return None
        if revoke_all:
            self._credentials.lock_open_challenges(user.id)
            self._credentials.lock_sessions(user.id)
        locked = self._db.scalar(select(AuthSession).where(
            AuthSession.token_digest == digest, AuthSession.user_id == user.id,
        ).with_for_update().execution_options(populate_existing=True))
        current = SessionService(self._db).resolve(session_token) if locked is not None else None
        if current is None or current.user_id != user.id:
            return None
        if row is not None and row.status not in {"DISABLED", "PENDING", "ENABLED"}:
            raise RuntimeError("invalid credential status")
        enabled = row is not None and row.status == "ENABLED"
        if (current.auth_level == "TOTP") != enabled:
            return None
        return user, row, current

    @staticmethod
    def _effective_status(row, now):
        if row is None or row.status == "DISABLED":
            return "DISABLED"
        if row.status == "PENDING":
            if row.pending_expires_at is None:
                raise RuntimeError("invalid pending expiry")
            return "PENDING" if now < row.pending_expires_at else "DISABLED"
        if row.status == "ENABLED":
            return "ENABLED"
        raise RuntimeError("invalid credential status")

    def status(self, *, session_token: str | None) -> StatusResult:
        """Read-only effective status. Expired pending is logically disabled.

        No cleanup mutation on GET, no key or TV5 required for a pure read.
        """
        db = self._db
        if db.in_transaction():
            return LifecycleFailure("SERVICE_UNAVAILABLE")
        digest = token_digest_or_none(session_token)
        if digest is None:
            return LifecycleFailure("UNAUTHENTICATED")
        try:
            with db.begin():
                initial = SessionService(db).resolve(session_token)
                if initial is None:
                    return LifecycleFailure("UNAUTHENTICATED")
                locked = self._locked_context(initial, session_token, digest)
                if locked is None:
                    return LifecycleFailure("UNAUTHENTICATED")
                _, row, current = locked
                now = database_now(db)
                if now >= current.expires_at:
                    return LifecycleFailure("UNAUTHENTICATED")
                state = self._effective_status(row, now)
                return StatusResponse(status=state, enabled=state == "ENABLED")
        except SQLAlchemyError:
            return LifecycleFailure("SERVICE_UNAVAILABLE")
        except Exception:
            return LifecycleFailure("INTERNAL_SERVER_ERROR")

    def cancel_setup(self, request: CancelSetupRequest, context: RequestContext, *,
                     session_token: str | None) -> LifecycleResult:
        """Cancel only pending state; no password or OTP verification here."""
        db, security = self._db, self._security
        if security is None or db.in_transaction():
            return LifecycleFailure("SERVICE_UNAVAILABLE")
        if not isinstance(request, CancelSetupRequest) or not isinstance(context, RequestContext):
            return LifecycleFailure("INTERNAL_SERVER_ERROR")
        digest = token_digest_or_none(session_token)
        if digest is None:
            return LifecycleFailure("UNAUTHENTICATED")
        try:
            with db.begin():
                initial = SessionService(db).resolve(session_token)
                if initial is None:
                    return LifecycleFailure("UNAUTHENTICATED")
                locked = self._locked_context(initial, session_token, digest)
                if locked is None:
                    return LifecycleFailure("UNAUTHENTICATED")
                user, row, current = locked
                if row is not None and row.status == "ENABLED":
                    security.record_event(db, user_id=user.id, context=context,
                        event_type="TWO_FACTOR_CANCEL", outcome="FAILED", reason="TWO_FACTOR_ALREADY_ENABLED")
                    return LifecycleFailure("TWO_FACTOR_ALREADY_ENABLED")
                if database_now(db) >= current.expires_at:
                    return LifecycleFailure("UNAUTHENTICATED")
                if row is not None and row.status == "PENDING":
                    self._credentials.clear(row)
                security.record_event(db, user_id=user.id, context=context,
                    event_type="TWO_FACTOR_CANCEL", outcome="SUCCESS")
                db.flush()
                if database_now(db) >= current.expires_at:
                    raise _LateLifecycleExpiry("UNAUTHENTICATED")
                return LifecycleSucceeded(LifecycleResponse(status="DISABLED", enabled=False,
                    reauthentication_required=False))
        except _LateLifecycleExpiry as exc:
            return LifecycleFailure(exc.code)
        except SQLAlchemyError:
            return LifecycleFailure("SERVICE_UNAVAILABLE")
        except Exception:
            return LifecycleFailure("INTERNAL_SERVER_ERROR")

    def enable(self, request: EnableRequest, context: RequestContext, *,
               session_token: str | None) -> LifecycleResult:
        if type(request) is not EnableRequest:
            return LifecycleFailure("INTERNAL_SERVER_ERROR")
        return self._change_state(request, context, session_token=session_token, enabling=True)

    def disable(self, request: DisableRequest, context: RequestContext, *,
                session_token: str | None) -> LifecycleResult:
        if type(request) is not DisableRequest:
            return LifecycleFailure("INTERNAL_SERVER_ERROR")
        return self._change_state(request, context, session_token=session_token, enabling=False)

    def _change_state(self, request, context, *, session_token, enabling):
        db, security, key = self._db, self._security, self._key
        if (security is None or key is None or db.in_transaction()
                or not callable(getattr(security, "check_reauth", None))
                or not callable(getattr(security, "record_otp", None))):
            return LifecycleFailure("SERVICE_UNAVAILABLE")
        if not isinstance(context, RequestContext):
            return LifecycleFailure("INTERNAL_SERVER_ERROR")
        digest = token_digest_or_none(session_token)
        if digest is None:
            return LifecycleFailure("UNAUTHENTICATED")
        try:
            with db.begin():
                result = self._change_state_in_transaction(request, context, session_token, digest, enabling)
                db.flush()
            return result
        except (SQLAlchemyError, SecretEncryptionError):
            return LifecycleFailure("SERVICE_UNAVAILABLE")
        except Exception:
            return LifecycleFailure("INTERNAL_SERVER_ERROR")

    def _change_state_in_transaction(self, request, context, session_token, digest, enabling):
        db, security, key = self._db, self._security, self._key
        scope: OtpScope = "ENROLLMENT" if enabling else "OTP"
        event = "TWO_FACTOR_ENABLE" if enabling else "TWO_FACTOR_DISABLE"
        initial = SessionService(db).resolve(session_token)
        if initial is None:
            return LifecycleFailure("UNAUTHENTICATED")
        # One call must lock BOTH sets of keys in global order, before User.
        gates = security.check_reauth(db, username=initial.username, user_id=initial.user_id,
                                      context=context, scope=scope)
        if not isinstance(gates, ReauthGates):
            raise RuntimeError("invalid re-auth gates")
        locked = self._locked_context(initial, session_token, digest, revoke_all=True)
        if locked is None:
            return LifecycleFailure("UNAUTHENTICATED")
        user, row, current = locked
        uid, username = user.id, user.username

        def audit(outcome, reason=None):
            security.record_event(db, user_id=uid, context=context,
                                  event_type=event, outcome=outcome, reason=reason)

        def password_attempt(outcome):
            security.record_password(db, username=username, user_id=uid, context=context, outcome=outcome)

        def otp_attempt(outcome):
            security.record_otp(db, user_id=uid, context=context, scope=scope, outcome=outcome)

        def reject(code, *, otp_outcome=None, outcome="FAILED", retry=None):
            if otp_outcome is not None:
                otp_attempt(otp_outcome)
            # Keep the existing TV5 audit taxonomy; ambiguity is internal only.
            audit(outcome, "INVALID_OTP" if code == "OTP_AMBIGUOUS" else code)
            return LifecycleFailure(code, retry)

        if not gates.password.allowed:
            password_attempt("BLOCKED")
            return reject("RATE_LIMITED", outcome="BLOCKED", retry=gates.password.retry_after)
        if not verify_password(request.password.get_secret_value(), user.password_hash):
            password_attempt("FAILED")
            return reject("INVALID_CREDENTIALS")
        password_attempt("SUCCESS")
        now = database_now(db)
        if now >= current.expires_at:
            return reject("UNAUTHENTICATED")
        if enabling:
            if row is not None and row.status == "ENABLED":
                return reject("TWO_FACTOR_ALREADY_ENABLED")
            if row is None or row.status != "PENDING":
                return reject("SETUP_NOT_PENDING")
            if row.pending_expires_at is None:
                raise RuntimeError("invalid pending expiry")
            if now >= row.pending_expires_at:
                return reject("SETUP_EXPIRED")
            deadline = row.pending_expires_at
        else:
            if row is None or row.status != "ENABLED":
                return reject("TWO_FACTOR_NOT_ENABLED")
            if current.auth_level != "TOTP":
                return reject("UNAUTHENTICATED")
            deadline = None
        if not gates.otp.allowed:
            return reject("RATE_LIMITED", otp_outcome="BLOCKED", outcome="BLOCKED",
                          retry=gates.otp.retry_after)
        if (row.algorithm, row.digits, row.period) != ("SHA1", 6, 30):
            raise RuntimeError("invalid stored TOTP profile")
        raw = decode_secret(decrypt_secret(row.encrypted_secret, key))
        now = database_now(db)
        if now >= current.expires_at:
            return reject("UNAUTHENTICATED")
        if deadline is not None and now >= deadline:
            return reject("SETUP_EXPIRED")
        match = match_totp(raw, request.otp, timestamp=now.timestamp(),
                           digits=row.digits, period=row.period, algorithm=row.algorithm, window=1)
        if not isinstance(match, TOTPMatchResult):
            raise RuntimeError("invalid core match result")
        if match.status is TOTPMatchStatus.NO_MATCH:
            return reject("INVALID_OTP", otp_outcome="FAILED")
        if match.status is TOTPMatchStatus.AMBIGUOUS:
            return reject("OTP_AMBIGUOUS", otp_outcome="FAILED")
        if match.status is not TOTPMatchStatus.MATCHED:
            raise RuntimeError("invalid core match status")
        step = match.matched_step
        if type(step) is not int or not 0 <= step <= (1 << 63) - 1:
            raise RuntimeError("invalid core match result")
        if not enabling:
            if row.last_used_time_step is None:
                raise RuntimeError("missing replay state")
            if step <= row.last_used_time_step:
                return reject("OTP_REPLAY", otp_outcome="FAILED")
        now = database_now(db)
        if now >= current.expires_at:
            return reject("UNAUTHENTICATED", otp_outcome="FAILED")
        if deadline is not None and now >= deadline:
            return reject("SETUP_EXPIRED", otp_outcome="FAILED")
        # Stage success mutations, including OTP audit. If late expiry occurs,
        # undo only this savepoint, preserve the password attempt, record failure.
        try:
            with db.begin_nested():
                if enabling:
                    self._credentials.activate(row, step=step, now=now)
                else:
                    self._credentials.clear(row)
                self._credentials.revoke_access(uid, now=now)
                otp_attempt("SUCCESS")
                audit("SUCCESS")
                db.flush()
                finished = database_now(db)
                if finished >= current.expires_at:
                    raise _LateLifecycleExpiry("UNAUTHENTICATED")
                if deadline is not None and finished >= deadline:
                    raise _LateLifecycleExpiry("SETUP_EXPIRED")
        except _LateLifecycleExpiry as exc:
            return reject(exc.code, otp_outcome="FAILED")
        state = "ENABLED" if enabling else "DISABLED"
        return LifecycleSucceeded(LifecycleResponse(status=state, enabled=enabling,
                            reauthentication_required=True))

    def verify_login_otp(self, *, user_id: int, challenge_token: str,
                         otp: str) -> LoginOtpResult:
        """Internal TV2 integration primitive, never a standalone endpoint.

        Preconditions: trusted TV2 has started a transaction, acquired TV5 OTP
        limiter locks and passed the gate. TV2 must wrap this call AND challenge
        consumption, session creation and success audit in its success savepoint.
        A VERIFIED result is provisional until that outer transaction commits.
        No commit, session issuance, challenge consumption or audit here.
        System/decryption/DB errors propagate; never count them as wrong OTP.
        """
        db = self._db
        if not db.in_transaction():
            raise RuntimeError("login verification requires caller transaction")
        if self._key is None:
            raise SecretEncryptionError("missing TOTP encryption configuration")
        if type(user_id) is not int or user_id <= 0:
            raise ValueError("invalid internal user ID")
        if token_digest_or_none(challenge_token) is None:
            return LoginOtpResult("INVALID_CHALLENGE")
        user, row = self._credentials.lock_for_user(user_id)
        if user is None or row is None or row.status != "ENABLED":
            return LoginOtpResult("INVALID_CHALLENGE")
        challenge = ChallengeService(db).lock_active(challenge_token, user_id=user_id)
        if challenge is None:
            return LoginOtpResult("INVALID_CHALLENGE")
        if (row.algorithm, row.digits, row.period) != ("SHA1", 6, 30):
            raise AuthStateError("invalid stored TOTP profile")
        if row.last_used_time_step is None:
            raise AuthStateError("missing replay state")
        raw = decode_secret(decrypt_secret(row.encrypted_secret, self._key))

        def active_at(now):
            return (challenge.consumed_at is None and challenge.revoked_at is None
                    and challenge.created_at <= now < challenge.expires_at)

        now = database_now(db)
        if not active_at(now):
            return LoginOtpResult("INVALID_CHALLENGE")
        match = match_totp(raw, otp, timestamp=now.timestamp(),
                           digits=row.digits, period=row.period, algorithm=row.algorithm, window=1)
        if not active_at(database_now(db)):
            return LoginOtpResult("INVALID_CHALLENGE")
        if not isinstance(match, TOTPMatchResult):
            raise RuntimeError("invalid core match result")
        if match.status is TOTPMatchStatus.NO_MATCH:
            return LoginOtpResult("INVALID_OTP")
        if match.status is TOTPMatchStatus.AMBIGUOUS:
            return LoginOtpResult("AMBIGUOUS")
        if match.status is not TOTPMatchStatus.MATCHED:
            raise RuntimeError("invalid core match status")
        step = match.matched_step
        if not is_new_step(step, row.last_used_time_step):
            return LoginOtpResult("REPLAY")
        try:
            with db.begin_nested():
                if not self._credentials.consume_login_step(
                    user_id=user_id, credential_id=row.id, step=step,
                ):
                    raise AuthStateError("locked replay state changed unexpectedly")
                db.flush()
                if not active_at(database_now(db)):
                    raise _LoginChallengeExpired
        except _LoginChallengeExpired:
            return LoginOtpResult("INVALID_CHALLENGE")
        return LoginOtpResult("VERIFIED", step)


class _LoginChallengeExpired(RuntimeError):
    """Undo the staged replay step when challenge expiry is detected."""
