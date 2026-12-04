"""Internal rate-limit types; not client-controlled request configuration."""
from dataclasses import dataclass
from typing import Literal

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
