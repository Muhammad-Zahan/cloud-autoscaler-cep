import pytest

from algorithm.statistics import bootstrap_ci, latency_summary, percentile


def test_percentile_interpolates():
    assert percentile([0, 10], 50) == 5


def test_bootstrap_ci_is_reproducible():
    stat = lambda xs: sum(xs) / len(xs)
    a = bootstrap_ci([1, 2, 3, 4], stat, resamples=500, seed=7)
    b = bootstrap_ci([1, 2, 3, 4], stat, resamples=500, seed=7)
    assert a == b
    assert a[1] <= a[0] <= a[2]


def test_latency_summary_includes_three_percentiles_and_intervals():
    result = latency_summary(list(range(1, 101)), resamples=500)
    for name in ("p50", "p99", "p99.9"):
        assert result[name] > 0
        assert result[f"{name}_ci95_low"] <= result[name]
        assert result[name] <= result[f"{name}_ci95_high"]


def test_percentile_rejects_empty_input():
    with pytest.raises(ValueError):
        percentile([], 99)
