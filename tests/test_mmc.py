
import math
import pytest

from algorithm.mmc import calculate_mmc


def test_zero_arrival_rate():
    result = calculate_mmc(0, 50, 10)

    assert result["stable"] is True
    assert result["utilisation"] == 0
    assert result["probability_wait"] == 0
    assert result["average_wait_seconds"] == 0


def test_stable_queue():
    result = calculate_mmc(100, 50, 5)

    assert result["stable"] is True
    assert result["utilisation"] == pytest.approx(0.4)


def test_unstable_queue():
    result = calculate_mmc(300, 50, 5)

    assert result["stable"] is False


def test_invalid_arrival_rate():
    with pytest.raises(ValueError):
        calculate_mmc(-10, 50, 5)


def test_invalid_service_rate():
    with pytest.raises(ValueError):
        calculate_mmc(100, 0, 5)


def test_invalid_worker_count():
    with pytest.raises(ValueError):
        calculate_mmc(100, 50, 0)


def test_wait_is_nonnegative():
    result = calculate_mmc(100, 50, 5)

    assert result["average_wait_seconds"] >= 0


def test_probability_is_valid():
    result = calculate_mmc(100, 50, 5)

    assert 0 <= result["probability_wait"] <= 1


def test_response_p99_is_present_and_above_service_median():
    result = calculate_mmc(100, 50, 5)
    assert result["response_p99_seconds"] > 0
    assert result["response_p99_seconds"] > math.log(2) / 50


def test_more_workers_reduce_utilisation():
    result_5 = calculate_mmc(100, 50, 5)
    result_6 = calculate_mmc(100, 50, 6)

    assert result_6["utilisation"] < result_5["utilisation"]


def test_more_workers_do_not_increase_wait():
    result_5 = calculate_mmc(100, 50, 5)
    result_6 = calculate_mmc(100, 50, 6)

    assert (
        result_6["average_wait_seconds"]
        <= result_5["average_wait_seconds"]
    )
