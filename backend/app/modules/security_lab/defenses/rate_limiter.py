"""Persistent, locked fixed-window rate limiter. No process-local counters."""
import base64
import binascii
from datetime import datetime, timedelta
import hashlib
import hmac
from ipaddress import ip_address
from math import ceil
import re

from app.modules.auth.schemas import normalize_username
from app.modules.security_lab.schemas import RateLimitDecision, RateLimitKey, RateLimitPolicy


def decode_identifier_key(value: str) -> bytes:
    if not isinstance(value, str) or re.fullmatch(r"[A-Za-z0-9_-]{43}=?", value) is None:
        raise ValueError("Invalid identifier HMAC configuration")
    try:
        raw = base64.b64decode(value.rstrip("=") + "=", altchars=b"-_", validate=True)
    except (ValueError, binascii.Error):
        raise ValueError("Invalid identifier HMAC configuration") from None
    if len(raw) != 32 or base64.urlsafe_b64encode(raw).decode().rstrip("=") != value.rstrip("="):
        raise ValueError("Invalid identifier HMAC configuration")
    return raw


def canonical_ip(value: str) -> str:
    if not isinstance(value, str) or "%" in value:
        raise ValueError("Invalid unscoped IP address")
    address = ip_address(value)
    return str(getattr(address, "ipv4_mapped", None) or address)


class RateLimiter:
    def __init__(self, identifier_key: bytes, *, policy: RateLimitPolicy | None = None):
        if not isinstance(identifier_key, bytes) or len(identifier_key) != 32:
            raise ValueError("Expected 32-byte identifier HMAC key")
        self._identifier_key = identifier_key
        self.policy = policy or RateLimitPolicy()

    def password_keys(self, username: str, ip: str) -> tuple[RateLimitKey, ...]:
        digest = hmac.new(self._identifier_key,
            ("secureauth:identifier:v1:" + normalize_username(username)).encode("utf-8"),
            hashlib.sha256).hexdigest()
        return (RateLimitKey("PASSWORD", "identifier:" + digest),
                RateLimitKey("PASSWORD", "ip:" + canonical_ip(ip)))

    def otp_keys(self, user_id: int | None, ip: str, scope="OTP") -> tuple[RateLimitKey, ...]:
        if scope not in {"OTP", "ENROLLMENT"}:
            raise ValueError("Invalid OTP scope")
        if user_id is not None and (type(user_id) is not int or user_id <= 0):
            raise ValueError("Invalid internal user ID")
        ip_key = RateLimitKey(scope, "ip:" + canonical_ip(ip))
        return (ip_key,) if user_id is None else (RateLimitKey(scope, f"user:{user_id}"), ip_key)

    @staticmethod
    def validate_time(now: datetime) -> None:
        if not isinstance(now, datetime) or now.tzinfo is None or now.utcoffset() is None:
            raise ValueError("Expected timezone-aware server time")

    def prepare(self, row, now: datetime) -> None:
        self.validate_time(now)
        if row.blocked_until is not None and now < row.blocked_until:
            return
        if (row.blocked_until is not None or (row.window_started_at is not None and
                now >= row.window_started_at + timedelta(seconds=self.policy.window_seconds))):
            row.failed_count = 0
            row.window_started_at = None
            row.blocked_until = None

    def decide(self, rows, keys, now: datetime) -> RateLimitDecision:
        self.validate_time(now)
        blocks = []
        for key in keys:
            row = rows[key]
            self.prepare(row, now)
            if row.blocked_until is not None and now < row.blocked_until:
                blocks.append(row.blocked_until)
        if blocks:
            return RateLimitDecision(False, max(1, ceil((max(blocks) - now).total_seconds())))
        return RateLimitDecision(True)

    def finish(self, rows, keys, outcome: str, now: datetime) -> None:
        self.validate_time(now)
        if outcome not in {"SUCCESS", "FAILED", "BLOCKED"}:
            raise ValueError("Invalid attempt outcome")
        if outcome == "BLOCKED":
            return
        for key in keys:
            row = rows[key]
            if outcome == "SUCCESS":
                if not key.scope_key.startswith("ip:"):
                    row.failed_count, row.window_started_at, row.blocked_until = 0, None, None
            else:
                self.prepare(row, now)
                if row.blocked_until is not None and now < row.blocked_until:
                    raise RuntimeError("Cannot verify a blocked admission")
                if row.failed_count == 0:
                    row.window_started_at = now
                row.failed_count += 1
                if row.failed_count >= self.policy.threshold(key):
                    row.blocked_until = now + timedelta(seconds=self.policy.block_seconds)
