"""TV5 production adapter. All operations share the caller's transaction."""
import base64
import binascii
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
import json
import os
from pathlib import Path
import re
import stat
from typing import Callable

from sqlalchemy import event, select
from sqlalchemy.orm import Session

from app.database.models import AuthSession, TotpCredential
from app.modules.auth.challenge_service import database_now, token_digest_or_none
from app.modules.auth.repository import UserRepository
from app.modules.auth.session_service import SessionService
from app.modules.auth.service import PasswordGate, RequestContext
from app.modules.two_factor.service import ReauthGates
from app.modules.security_lab import repository
from app.modules.security_lab.defenses.rate_limiter import RateLimiter, canonical_ip
from app.modules.security_lab.defenses.security_logger import RETENTION_DAYS, canonical_event, write_event
from app.modules.security_lab.schemas import (
    ClockDriftResult, HistoryItem, HistoryResponse, RateLimitResult, ReplayResult,
    StatisticsResponse,
)

_STATE = "tv5_rate_admission"


@event.listens_for(Session, "after_transaction_end")
def _clear_admission(db, transaction):
    if transaction.parent is None:
        db.info.pop(_STATE, None)


@dataclass(frozen=True)
class _Admission:
    transaction: object
    adapter: object
    context: RequestContext
    rows: dict
    groups: dict
    gates: dict


class SecurityAdapter:
    def __init__(self, identifier_key: bytes, *, clock: Callable = database_now, policy=None):
        # Clock override is trusted constructor injection for tests, never HTTP config.
        self._limiter = RateLimiter(identifier_key, policy=policy)
        self._clock = clock

    def _admit(self, db, context, groups):
        if not isinstance(context, RequestContext) or not db.in_transaction() or db.in_nested_transaction():
            raise RuntimeError("Admission requires caller root transaction and trusted context")
        if _STATE in db.info:
            raise RuntimeError("Acquire all limiter keys once before business locks")
        keys = tuple(sorted({key for group in groups.values() for key in group}))
        rows = repository.lock_states(db, keys)
        now = self._clock(db)  # after every limiter lock, not transaction-start time
        gates = {}
        for scope, group in groups.items():
            decision = self._limiter.decide(rows, group, now)
            gates[scope] = PasswordGate(decision.allowed, decision.retry_after)
        db.flush()
        db.info[_STATE] = _Admission(db.get_transaction(), self, context, rows, groups, gates)
        return gates

    def _finish(self, db, context, scope, keys, outcome, user_id=None, identifier_digest=None):
        admission = db.info.get(_STATE)
        if (admission is None or admission.transaction is not db.get_transaction()
                or admission.adapter is not self or admission.context != context
                or admission.groups.get(scope) != keys):
            raise RuntimeError("No matching admission in caller transaction")
        if outcome not in {"SUCCESS", "FAILED", "BLOCKED"}:
            raise ValueError("Invalid attempt outcome")
        if (outcome == "BLOCKED") == admission.gates[scope].allowed:
            raise RuntimeError("Attempt outcome contradicts admission")
        now = self._clock(db)
        # Check/insert attempt BEFORE state mutation; rollback/savepoints restore both.
        repository.add_attempt(db, context=context, scope=scope, outcome=outcome,
            user_id=user_id, identifier_digest=identifier_digest,
            ip=canonical_ip(context.ip_address), now=now)
        self._limiter.finish(admission.rows, keys, outcome, now)
        db.flush()

    def check_password(self, db, *, username, context):
        keys = self._limiter.password_keys(username, context.ip_address)
        return self._admit(db, context, {"PASSWORD": keys})["PASSWORD"]

    def record_password(self, db, *, username, user_id, context, outcome):
        keys = self._limiter.password_keys(username, context.ip_address)
        self._finish(db, context, "PASSWORD", keys, outcome, user_id, keys[0].scope_key[11:])

    def check_reauth(self, db, *, username, user_id, context, scope):
        password = self._limiter.password_keys(username, context.ip_address)
        otp = self._limiter.otp_keys(user_id, context.ip_address, scope)
        gates = self._admit(db, context, {"PASSWORD": password, scope: otp})
        return ReauthGates(gates["PASSWORD"], gates[scope])

    def check_otp(self, db, *, user_id, context, scope="OTP"):
        if scope != "OTP":
            raise ValueError("Login admission requires OTP scope")
        keys = self._limiter.otp_keys(user_id, context.ip_address)
        return self._admit(db, context, {"OTP": keys})["OTP"]

    def record_otp(self, db, *, user_id, context, scope, outcome):
        if user_id is None:
            if scope != "OTP" or outcome not in {"FAILED", "BLOCKED"}:
                raise ValueError("Unknown challenge cannot succeed")
            # TV2 may discover an account was deleted after the initial lookup.
            # Retain exactly the already locked keys, but never write a stale FK.
            admission = db.info.get(_STATE)
            keys = (admission.groups.get("OTP") if admission is not None else None)
            if keys is None:
                raise RuntimeError("No OTP admission for unknown challenge")
            self._finish(db, context, "OTP", keys, outcome)
            return
        if type(user_id) is not int or user_id <= 0:
            raise ValueError("Expected internal user ID")
        keys = self._limiter.otp_keys(user_id, context.ip_address, scope)
        self._finish(db, context, scope, keys, outcome, user_id)

    def record_invalid_challenge(self, db, *, context, outcome):
        if outcome not in {"FAILED", "BLOCKED"}:
            raise ValueError("Invalid challenge cannot succeed")
        keys = self._limiter.otp_keys(None, context.ip_address)
        self._finish(db, context, "OTP", keys, outcome)

    def record_event(self, db, *, user_id, context, event_type, outcome, reason=None):
        if not db.in_transaction() or not isinstance(context, RequestContext):
            raise RuntimeError("Audit requires caller transaction and trusted context")
        admission = db.info.get(_STATE)
        if admission is not None and admission.context != context:
            raise RuntimeError("Audit context must match rate-limit admission")
        write_event(db, user_id=user_id, context=context, event_type=event_type,
                    outcome=outcome, reason=reason, ip=canonical_ip(context.ip_address),
                    now=self._clock(db))


@dataclass(frozen=True, slots=True)
class RetentionResult:
    cutoff: datetime
    dry_run: bool
    attempts: int
    events: int


def prune_security_logs(db, *, dry_run=True, batch_size=1000) -> RetentionResult:
    """Explicit maintenance entry point; no scheduler, HTTP endpoint or commit."""
    if type(dry_run) is not bool or type(batch_size) is not int or not 1 <= batch_size <= 1000:
        raise ValueError("Invalid retention options")
    if (not db.in_transaction() or db.in_nested_transaction() or
            db.get_bind().dialect.name != "postgresql" or _STATE in db.info or
            "tv5_audit_request" in db.info or db.new or db.dirty or db.deleted):
        raise RuntimeError("Retention requires a separate caller-owned PostgreSQL transaction")
    cutoff = database_now(db) - timedelta(days=RETENTION_DAYS)
    counts = repository.prune_security_records(db, cutoff=cutoff, batch_size=batch_size, dry_run=dry_run)
    return RetentionResult(cutoff, dry_run, **counts)


class SecurityReadFailure(Exception):
    """Fixed public code only; never include database, cookie or artifact contents."""
    def __init__(self, code):
        self.code = code
        super().__init__(code)


def _encode_cursor(timestamp, row_id):
    payload = json.dumps([timestamp.astimezone(timezone.utc).isoformat(), row_id],
                         separators=(",", ":")).encode("ascii")
    return base64.urlsafe_b64encode(payload).decode("ascii").rstrip("=")


def _decode_cursor(value):
    try:
        if not isinstance(value, str) or re.fullmatch(r"[A-Za-z0-9_-]{1,192}", value) is None:
            raise ValueError
        raw = base64.b64decode(value + "=" * (-len(value) % 4), altchars=b"-_", validate=True)
        parts = json.loads(raw)
        if not isinstance(parts, list) or len(parts) != 2 or not isinstance(parts[0], str):
            raise ValueError
        timestamp, row_id = datetime.fromisoformat(parts[0]), parts[1]
        if (timestamp.utcoffset() != timedelta(0) or type(row_id) is not int
                or not 0 < row_id < 2**63 or _encode_cursor(timestamp, row_id) != value):
            raise ValueError
        return timestamp, row_id
    except (ValueError, TypeError, OverflowError, UnicodeError, binascii.Error):
        raise SecurityReadFailure("VALIDATION_ERROR") from None


_ARTIFACT_ROOT = Path(__file__).resolve().parents[4] / "data" / "experiments"
_ARTIFACTS = {
    "rate-limit": ("rate_limit_results.json", RateLimitResult),
    "clock-drift": ("clock_drift_results.json", ClockDriftResult),
    "replay": ("replay_results.json", ReplayResult),
}
_MAX_ARTIFACT_BYTES = 1024 * 1024


def _unique_object(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise ValueError("Duplicate JSON key")
        result[key] = value
    return result


def _invalid_json_constant(value):
    raise ValueError("Non-finite JSON number")


def read_lab_artifact(scenario):
    """Fixed, bounded local reads; no lab execution and no client file paths."""
    filename, schema = _ARTIFACTS[scenario]
    path = _ARTIFACT_ROOT / filename
    try:
        # Reject links, directories and paths redirected outside the fixed folder.
        if path.is_symlink() or path.resolve() != _ARTIFACT_ROOT.resolve() / filename:
            raise ValueError("Invalid artifact path")
        with path.open("rb") as stream:
            if not stat.S_ISREG(os.fstat(stream.fileno()).st_mode):
                raise ValueError("Invalid artifact file")
            data = stream.read(_MAX_ARTIFACT_BYTES + 1)
        if not data or len(data) > _MAX_ARTIFACT_BYTES:
            raise ValueError("Invalid artifact size")
        # Check duplicate keys before Pydantic's strict JSON validation. The typed
        # schema rejects extra fields at every level, including secret payloads.
        json.loads(data, object_pairs_hook=_unique_object, parse_constant=_invalid_json_constant)
        return schema.model_validate_json(data)
    except FileNotFoundError:
        raise SecurityReadFailure("LAB_RESULT_NOT_FOUND") from None
    except (OSError, ValueError, RecursionError):
        raise SecurityReadFailure("SERVICE_UNAVAILABLE") from None


class SecurityReadService:
    """Protected reads use a fresh transaction and never renew or issue sessions."""
    def __init__(self, db):
        self._db = db

    def _authorize(self, token):
        db = self._db
        initial = SessionService(db).resolve(token)
        if initial is None:
            raise SecurityReadFailure("UNAUTHENTICATED")
        # Same parent-first lock convention as TV2/TV4. Locks serialize reads
        # with credential changes and session revocation by cooperating writers.
        if UserRepository(db).lock_by_id(initial.user_id) is None:
            raise SecurityReadFailure("UNAUTHENTICATED")
        credential = db.scalar(select(TotpCredential).where(
            TotpCredential.user_id == initial.user_id).with_for_update()
            .execution_options(populate_existing=True))
        locked = db.scalar(select(AuthSession).where(
            AuthSession.token_digest == token_digest_or_none(token),
            AuthSession.user_id == initial.user_id).with_for_update()
            .execution_options(populate_existing=True))
        current = SessionService(db).resolve(token) if locked is not None else None
        if current is None or current.user_id != initial.user_id:
            raise SecurityReadFailure("UNAUTHENTICATED")
        if credential is not None and credential.status not in {"DISABLED", "PENDING", "ENABLED"}:
            raise SecurityReadFailure("SERVICE_UNAVAILABLE")
        if (credential is not None and credential.status == "ENABLED") != (current.auth_level == "TOTP"):
            raise SecurityReadFailure("UNAUTHENTICATED")
        return current

    def read(self, token, operation):
        if token_digest_or_none(token) is None:
            raise SecurityReadFailure("UNAUTHENTICATED")
        if self._db.in_transaction():
            raise SecurityReadFailure("SERVICE_UNAVAILABLE")
        with self._db.begin():
            current = self._authorize(token)
            result = operation(current.user_id)
            # Reject late expiry after database or file reads, before response.
            if database_now(self._db) >= current.expires_at:
                raise SecurityReadFailure("UNAUTHENTICATED")
            return result

    def history(self, user_id, *, limit=20, cursor=None):
        if type(limit) is not int or not 1 <= limit <= 100:
            raise SecurityReadFailure("VALIDATION_ERROR")
        boundary = _decode_cursor(cursor) if cursor is not None else None
        if boundary is not None and not repository.history_boundary_exists(
                self._db, user_id=user_id, timestamp=boundary[0], row_id=boundary[1]):
            raise SecurityReadFailure("VALIDATION_ERROR")
        rows = repository.history_page(self._db, user_id=user_id, limit=limit, boundary=boundary)
        items = []
        for row in rows[:limit]:
            # Do not reflect unrecognized legacy/raw SQL strings through history.
            try:
                event_type, outcome, reason = canonical_event(row.event_type, row.outcome, row.reason)
            except ValueError:
                raise SecurityReadFailure("SERVICE_UNAVAILABLE") from None
            items.append(HistoryItem(event_type=event_type, outcome=outcome, reason=reason,
                                     created_at=row.created_at.astimezone(timezone.utc)))
        next_cursor = (_encode_cursor(rows[limit - 1].created_at, rows[limit - 1].id)
                       if len(rows) > limit else None)
        return HistoryResponse(items=items, next_cursor=next_cursor)

    def statistics(self, user_id):
        end = database_now(self._db).astimezone(timezone.utc)
        counts = repository.security_statistics(self._db, user_id=user_id,
                                                 start=end - timedelta(days=7), end=end)
        return StatisticsResponse(**counts)
