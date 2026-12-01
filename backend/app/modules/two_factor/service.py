"""TV4 Sprint 04: pending enrollment orchestration, not an HTTP endpoint.

Requires TV5's real AuthSecurityPort before runtime wiring. Uses the shared
PASSWORD limiter for password re-auth (BR-AUTH-169). Enrollment OTP scope is
separate and is not implemented here. Never default-allow a missing adapter.
"""
from dataclasses import dataclass, field
from datetime import timedelta
from math import ceil
from typing import Literal

from sqlalchemy import select
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

from app.core.security import verify_password
from app.database.models import AuthSession
from app.modules.auth.challenge_service import database_now, token_digest_or_none
from app.modules.auth.service import AuthSecurityPort, PasswordGate, RequestContext
from app.modules.auth.session_service import SessionService
from app.modules.qrcode.qr_generator import generate_qr_data_url
from app.modules.qrcode.uri_builder import build_otpauth_uri
from app.modules.two_factor.encryption import SecretEncryptionError, encrypt_secret
from app.modules.two_factor.repository import CredentialRepository
from app.modules.two_factor.schemas import SetupRequest, SetupResponse
from app.modules.two_factor.secret_manager import generate_secret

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
