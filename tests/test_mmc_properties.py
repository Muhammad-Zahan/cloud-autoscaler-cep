
import math
from hypothesis import given, settings, strategies as st

from algorithm.mmc import calculate_mmc


@settings(max_examples=10000, deadline=None)
@given(
    arrival_rate=st.floats(
        min_value=0,
        max_value=10000,
        allow_nan=False,
        allow_infinity=False
    ),
    service_rate=st.floats(
        min_value=1,
        max_value=100,
        allow_nan=False,
        allow_infinity=False
    ),
    workers=st.integers(min_value=1, max_value=100)
)
def test_mmc_properties(arrival_rate, service_rate, workers):
    result = calculate_mmc(
        arrival_rate,
        service_rate,
        workers
    )

    assert 0 <= result["utilisation"]
    assert not math.isnan(result["utilisation"])

    if result["stable"]:
        assert result["utilisation"] < 1
        assert 0 <= result["probability_wait"] <= 1
        assert result["average_wait_seconds"] >= 0
    else:
        assert result["utilisation"] >= 1


@settings(max_examples=10000, deadline=None)
@given(
    arrival_rate=st.floats(
        min_value=0,
        max_value=10000,
        allow_nan=False,
        allow_infinity=False
    )
)
def test_zero_arrival_always_has_zero_wait(arrival_rate):
    if arrival_rate == 0:
        result = calculate_mmc(arrival_rate, 50, 10)

        assert result["average_wait_seconds"] == 0
        assert result["probability_wait"] == 0
