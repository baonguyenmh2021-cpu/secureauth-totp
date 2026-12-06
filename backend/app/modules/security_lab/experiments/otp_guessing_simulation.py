"""Bounded synthetic failure workload; no OTP guessing or network traffic."""
from datetime import datetime, timezone
from types import SimpleNamespace
from time import perf_counter_ns
from app.modules.security_lab.analysis.metrics import percentile95
from app.modules.security_lab.defenses.rate_limiter import RateLimiter

def run():
    limiter = RateLimiter(bytes(range(32)))
    keys = limiter.otp_keys(1, "127.0.0.1")
    rows = {k: SimpleNamespace(failed_count=0, window_started_at=None, blocked_until=None) for k in keys}
    now = datetime(2026, 12, 2, tzinfo=timezone.utc)
    checked = 0
    samples = []
    for _ in range(20):
        start = perf_counter_ns()
        if limiter.decide(rows, keys, now).allowed:
            checked += 1
            limiter.finish(rows, keys, "FAILED", now)
        samples.append((perf_counter_ns() - start) / 1_000_000)
    return dict(before=dict(total=20, checked=20, blocked=0, accepted=0),
                after=dict(total=20, checked=checked, blocked=20-checked, accepted=0), p95_ms=percentile95(samples))
