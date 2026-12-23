
import math


def _response_cdf(t, service_rate, workers, arrival_rate, probability_wait):
    """CDF of M/M/c response time: queue wait plus exponential service."""
    if t <= 0:
        return 0.0
    alpha = workers * service_rate - arrival_rate
    service_cdf = -math.expm1(-service_rate * t)
    if probability_wait == 0:
        return service_cdf
    if math.isclose(alpha, service_rate, rel_tol=1e-10, abs_tol=1e-12):
        waited_cdf = 1 - math.exp(-service_rate * t) * (1 + service_rate * t)
    else:
        survival = (service_rate * math.exp(-alpha * t)
                    - alpha * math.exp(-service_rate * t)) / (service_rate - alpha)
        waited_cdf = 1 - survival
    return (1 - probability_wait) * service_cdf + probability_wait * waited_cdf


def _response_quantile(probability, service_rate, workers, arrival_rate, probability_wait):
    low, high = 0.0, 1.0 / service_rate
    while _response_cdf(high, service_rate, workers, arrival_rate, probability_wait) < probability:
        high *= 2
    for _ in range(80):
        middle = (low + high) / 2
        if _response_cdf(middle, service_rate, workers, arrival_rate, probability_wait) < probability:
            low = middle
        else:
            high = middle
    return high


def calculate_mmc(arrival_rate, service_rate, workers):

    if arrival_rate < 0 or service_rate <= 0 or workers <= 0:
        raise ValueError("Invalid input values.")

    total_capacity = workers * service_rate
    utilisation = arrival_rate / total_capacity

    if utilisation >= 1:
        return {
            "stable": False,
            "utilisation": utilisation,
            "probability_wait": 1.0,
            "average_wait_seconds": math.inf
        }

    if arrival_rate == 0:
        return {
            "stable": True,
            "utilisation": 0.0,
            "probability_wait": 0.0,
            "average_wait_seconds": 0.0,
            "response_p99_seconds": -math.log(0.01) / service_rate
        }

    offered_load = arrival_rate / service_rate

    # Handle extremely small positive arrival rates.
    if offered_load == 0:
        return {
            "stable": True,
            "utilisation": utilisation,
            "probability_wait": 0.0,
            "average_wait_seconds": 0.0
        }

    log_terms = []

    for n in range(workers):
        log_term = (
            n * math.log(offered_load)
            - math.lgamma(n + 1)
        )
        log_terms.append(log_term)

    log_last_term = (
        workers * math.log(offered_load)
        - math.lgamma(workers + 1)
        - math.log1p(-utilisation)
    )

    maximum = max(max(log_terms), log_last_term)

    sum_terms = sum(
        math.exp(term - maximum)
        for term in log_terms
    )

    last_term = math.exp(log_last_term - maximum)

    probability_wait = last_term / (sum_terms + last_term)

    average_wait = (
        probability_wait /
        (total_capacity - arrival_rate)
    )

    response_p99 = _response_quantile(
        0.99, service_rate, workers, arrival_rate, probability_wait
    )

    return {
        "stable": True,
        "utilisation": utilisation,
        "probability_wait": probability_wait,
        "average_wait_seconds": average_wait,
        "response_p99_seconds": response_p99
    }
