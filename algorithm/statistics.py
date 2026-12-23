"""Percentiles and reproducible percentile-bootstrap confidence intervals."""

from __future__ import annotations

import math
import random
from collections.abc import Callable, Iterable


def percentile(values: Iterable[float], p: float) -> float:
    data = sorted(float(x) for x in values)
    if not data:
        raise ValueError("at least one observation is required")
    if not 0 <= p <= 100:
        raise ValueError("percentile must be in [0, 100]")
    position = (len(data) - 1) * p / 100
    lower, upper = math.floor(position), math.ceil(position)
    return data[lower] + (data[upper] - data[lower]) * (position - lower)


def bootstrap_ci(
    values: Iterable[float],
    statistic: Callable[[list[float]], float],
    confidence: float = 0.95,
    resamples: int = 10_000,
    seed: int = 439,
) -> tuple[float, float, float]:
    """Return estimate and percentile-bootstrap CI, resampling observations."""
    data = [float(x) for x in values]
    if not data:
        raise ValueError("at least one observation is required")
    if not 0 < confidence < 1 or resamples < 100:
        raise ValueError("confidence must be in (0,1) and resamples at least 100")
    rng = random.Random(seed)
    n = len(data)
    estimates = [statistic([data[rng.randrange(n)] for _ in range(n)]) for _ in range(resamples)]
    alpha = (1 - confidence) / 2
    return statistic(data), percentile(estimates, alpha * 100), percentile(estimates, (1 - alpha) * 100)


def latency_summary(values: Iterable[float], resamples: int = 10_000, seed: int = 439) -> dict[str, float | int]:
    """Report p50/p99/p99.9 and two-sided 95% percentile-bootstrap CIs."""
    data = [float(x) for x in values]
    if not data:
        raise ValueError("at least one latency observation is required")
    result: dict[str, float | int] = {"n": len(data)}
    for p in (50.0, 99.0, 99.9):
        point, low, high = bootstrap_ci(
            data, lambda sample, q=p: percentile(sample, q),
            confidence=0.95, resamples=resamples, seed=seed + int(p * 10),
        )
        name = f"p{p:g}"
        result[name] = point
        result[f"{name}_ci95_low"] = low
        result[f"{name}_ci95_high"] = high
    return result


def summarize_runs(values: Iterable[float], resamples: int = 10_000, seed: int = 439) -> dict[str, float | int]:
    """Summarize independent run-level measurements with bootstrap CIs."""
    data = [float(x) for x in values]
    if len(data) < 2:
        raise ValueError("at least two independent runs are required")
    mean, lower, upper = bootstrap_ci(data, lambda xs: sum(xs) / len(xs), resamples=resamples, seed=seed)
    return {"runs": len(data), "mean": mean, "mean_ci95_low": lower, "mean_ci95_high": upper,
            "p50": percentile(data, 50), "p99": percentile(data, 99), "p999": percentile(data, 99.9)}
