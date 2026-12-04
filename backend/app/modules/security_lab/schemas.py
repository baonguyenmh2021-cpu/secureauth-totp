"""Internal rate-limit types and explicit public Security/Lab response schemas."""
from dataclasses import dataclass
from datetime import datetime, timezone
from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

RateLimitScope = Literal["PASSWORD", "OTP", "ENROLLMENT"]
SCOPES = frozenset({"PASSWORD", "OTP", "ENROLLMENT"})


@dataclass(frozen=True, order=True, slots=True)
class RateLimitKey:
    scope: RateLimitScope
    scope_key: str

    def __post_init__(self):
        if self.scope not in SCOPES or not isinstance(self.scope_key, str):
            raise ValueError("Invalid rate-limit key")
        if not self.scope_key.startswith(("identifier:", "user:", "ip:")) or len(self.scope_key) > 128:
            raise ValueError("Invalid rate-limit key")


@dataclass(frozen=True, slots=True)
class RateLimitPolicy:
    account_failures: int = 5
    ip_failures: int = 30
    window_seconds: int = 60
    block_seconds: int = 60

    def __post_init__(self):
        for value in (self.account_failures, self.ip_failures, self.window_seconds, self.block_seconds):
            if type(value) is not int or value < 1:
                raise ValueError("Rate-limit policy requires positive integers")

    def threshold(self, key: RateLimitKey) -> int:
        return self.ip_failures if key.scope_key.startswith("ip:") else self.account_failures


@dataclass(frozen=True, slots=True)
class RateLimitDecision:
    allowed: bool
    retry_after: int | None = None


class PublicModel(BaseModel):
    """Explicit public fields only; never serialize database models wholesale."""
    model_config = ConfigDict(extra="forbid", strict=True, allow_inf_nan=False)


class HistoryItem(PublicModel):
    event_type: Annotated[str, Field(pattern=r"^[A-Z][A-Z0-9_]{0,63}$")]
    created_at: datetime
    outcome: Literal["SUCCESS", "FAILED", "BLOCKED", "INFO"]
    reason: Annotated[str, Field(pattern=r"^[A-Z][A-Z0-9_]{0,99}$")] | None


class HistoryResponse(PublicModel):
    items: list[HistoryItem]
    next_cursor: str | None


Count = Annotated[int, Field(ge=0, le=2**63 - 1)]


class StatisticsResponse(PublicModel):
    period_days: Literal[7] = 7
    login_success: Count
    login_failed: Count
    otp_failed: Count
    rate_limited: Count


class LabProfile(PublicModel):
    algorithm: Literal["SHA1"]
    digits: Literal[6]
    period: Literal[30]
    t0: Literal[0]
    window: Annotated[int, Field(ge=0, le=2)]


class LabPolicy(PublicModel):
    account_failures: Literal[5]
    ip_failures: Literal[30]
    window_seconds: Literal[60]
    block_seconds: Literal[60]


class LabConfig(PublicModel):
    profile: LabProfile
    iterations: Annotated[int, Field(ge=1, le=1_000_000)]
    # All scenarios carry the fixed project policy, even when not exercised.
    policy: LabPolicy


class LabResult(PublicModel):
    source: Literal["simulation", "measured"]
    run_id: Annotated[str, Field(pattern=r"^[A-Za-z0-9][A-Za-z0-9_-]{0,63}$")]
    commit: Annotated[str, Field(pattern=r"^[0-9a-f]{40}$")]
    config: LabConfig
    measured_at: datetime
    component: Literal["simulation", "core_totp", "rate_limiter", "two_factor_service", "auth_http"]
    dirty: bool = False
    patch_sha256: Annotated[str, Field(pattern=r"^[0-9a-f]{64}$")] | None = None

    @model_validator(mode="after")
    def provenance(self):
        if (self.source == "simulation") != (self.component == "simulation"):
            raise ValueError("Inconsistent experiment source")
        if self.dirty != (self.patch_sha256 is not None):
            raise ValueError("Dirty source requires patch hash")
        return self

    @field_validator("measured_at")
    @classmethod
    def require_utc(cls, value):
        if value.utcoffset() != timezone.utc.utcoffset(value):
            raise ValueError("Expected UTC timestamp")
        return value.astimezone(timezone.utc)


class GuessingCounts(PublicModel):
    total: Count
    checked: Count
    blocked: Count
    accepted: Count

    @model_validator(mode="after")
    def coherent_counts(self):
        if self.checked + self.blocked != self.total or self.accepted > self.checked:
            raise ValueError("Inconsistent experiment counts")
        return self


class RateLimitResult(LabResult):
    before: GuessingCounts
    after: GuessingCounts
    # Defended harness request latency, milliseconds; null if not measured.
    p95_ms: Annotated[float, Field(ge=0)] | None

    @model_validator(mode="after")
    def same_inputs(self):
        if self.before.total != self.after.total or self.before.blocked != 0:
            raise ValueError("Inconsistent comparison inputs")
        return self


class DriftRow(PublicModel):
    server_time: Annotated[int, Field(ge=0)]
    client_time: Annotated[int, Field(ge=0)]
    window: Annotated[int, Field(ge=0, le=2)]
    matched_step: Annotated[int, Field(ge=0)] | None
    accepted: bool

    @model_validator(mode="after")
    def coherent_match(self):
        if self.accepted != (self.matched_step is not None):
            raise ValueError("Inconsistent match")
        return self


class ClockDriftResult(LabResult):
    rows: Annotated[list[DriftRow], Field(min_length=1, max_length=10000)]


class ReplayRow(PublicModel):
    case_id: Literal["sequential", "concurrent"]
    attempts: Count
    accepted: Count
    rejected: Count

    @model_validator(mode="after")
    def coherent_counts(self):
        if self.accepted + self.rejected != self.attempts:
            raise ValueError("Inconsistent replay counts")
        return self


class ReplayResult(LabResult):
    rows: Annotated[list[ReplayRow], Field(min_length=1, max_length=10000)]


class LabNotFoundResponse(PublicModel):
    code: Literal["LAB_RESULT_NOT_FOUND"] = "LAB_RESULT_NOT_FOUND"
    message: str = "Chưa có kết quả thí nghiệm."
    request_id: str
