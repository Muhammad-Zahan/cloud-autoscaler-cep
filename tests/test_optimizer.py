
import pytest
from algorithm.optimizer import optimize_workers


def test_optimizer_returns_valid_worker_count():
    result = optimize_workers(1000)

    assert result["workers"] >= 15
    assert result["workers"] <= 1000


def test_optimizer_returns_stable_utilisation():
    result = optimize_workers(1000)

    assert result["utilisation"] < 1


def test_optimizer_respects_wait_limit():
    result = optimize_workers(1000)

    assert result["average_wait_seconds"] <= 0.1


def test_higher_traffic_needs_at_least_as_many_workers():
    low = optimize_workers(500)
    high = optimize_workers(2000)

    assert high["workers"] >= low["workers"]


def test_negative_traffic_is_rejected():
    with pytest.raises(ValueError):
        optimize_workers(-100)


def test_zero_traffic_is_handled():
    result = optimize_workers(0)

    assert result["workers"] >= 15
    assert result["utilisation"] == 0
