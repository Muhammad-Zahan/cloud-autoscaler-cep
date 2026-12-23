
import pytest
from algorithm.optimizer import early_spike_fallback, optimize_workers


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
    assert result["response_p99_seconds"] <= 0.3


def test_optimizer_respects_requested_p99_target():
    result = optimize_workers(1000, target_p99_seconds=0.2)
    assert result["response_p99_seconds"] <= 0.2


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


def test_early_spike_fallback_accounts_for_backlog():
    result = early_spike_fallback(20, 900, cold_start_seconds=45)
    assert result["predicted_rps"] == 40
    assert result["mode"] == "queue_fallback"
