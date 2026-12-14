
import math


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
            "average_wait_seconds": 0.0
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

    return {
        "stable": True,
        "utilisation": utilisation,
        "probability_wait": probability_wait,
        "average_wait_seconds": average_wait
    }
