def ratio(numerator: int, denominator: int) -> float:
    if not 0 <= numerator <= denominator or denominator <= 0:
        raise ValueError("Invalid counts")
    return numerator / denominator


def percentile95(samples):
    """Nearest-rank p95 in milliseconds; no samples means not measured."""
    from math import ceil, isfinite
    values = sorted(samples)
    if any(not isfinite(v) or v < 0 for v in values):
        raise ValueError("Invalid latency")
    return float(values[ceil(.95 * len(values)) - 1]) if values else None
