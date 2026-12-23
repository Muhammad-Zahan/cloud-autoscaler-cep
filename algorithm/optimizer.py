"""Select the least-cost worker count that satisfies M/M/c response SLOs."""

from __future__ import annotations

from algorithm.mmc import calculate_mmc

SERVICE_RATE = 50.0  # theoretical service rate from 20 ms/request, not measured capacity
MIN_WORKERS = 15
MAX_WORKERS = 1000
MAX_WAIT_SECONDS = 0.1
TARGET_P99_SECONDS = 0.3
WORKER_COST_PER_SECOND = 1.0  # normalized cost unit; report USD only with a sourced price


def optimize_workers(
    predicted_rps: float,
    service_rate: float = SERVICE_RATE,
    min_workers: int = MIN_WORKERS,
    max_workers: int = MAX_WORKERS,
    max_wait_seconds: float = MAX_WAIT_SECONDS,
    target_p99_seconds: float = TARGET_P99_SECONDS,
    worker_cost_per_second: float = WORKER_COST_PER_SECOND,
) -> dict[str, float | int]:
    if predicted_rps < 0 or service_rate <= 0:
        raise ValueError("traffic must be nonnegative and service rate positive")
    if min_workers < 1 or max_workers < min_workers:
        raise ValueError("invalid worker bounds")
    if max_wait_seconds <= 0 or target_p99_seconds <= 0 or worker_cost_per_second < 0:
        raise ValueError("SLOs must be positive and worker cost nonnegative")

    for workers in range(min_workers, max_workers + 1):
        result = calculate_mmc(predicted_rps, service_rate, workers)
        if not result["stable"]:
            continue
        if (result["average_wait_seconds"] <= max_wait_seconds and
                result["response_p99_seconds"] <= target_p99_seconds):
            return {
                "predicted_rps": predicted_rps,
                "workers": workers,
                "service_rate_per_worker_rps": service_rate,
                "utilisation": result["utilisation"],
                "probability_wait": result["probability_wait"],
                "average_wait_seconds": result["average_wait_seconds"],
                "response_p99_seconds": result["response_p99_seconds"],
                "estimated_cost_units_per_second": workers * worker_cost_per_second,
            }
    raise RuntimeError("no worker count within configured bounds satisfies the SLO")


def early_spike_fallback(
    arrival_rps: float,
    queue_depth: int,
    cold_start_seconds: float = 45.0,
    **optimizer_options,
) -> dict[str, float | int]:
    """Scale for current arrivals plus backlog drain while new pods start."""
    if queue_depth < 0 or cold_start_seconds <= 0:
        raise ValueError("queue depth must be nonnegative and cold start positive")
    backlog_drain_rps = queue_depth / cold_start_seconds
    result = optimize_workers(arrival_rps + backlog_drain_rps, **optimizer_options)
    result["observed_arrival_rps"] = arrival_rps
    result["queue_depth"] = queue_depth
    result["backlog_drain_rps"] = backlog_drain_rps
    result["mode"] = "queue_fallback"
    return result


if __name__ == "__main__":
    import argparse

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("arrival_rps", type=float)
    parser.add_argument("--service-rate", type=float, default=SERVICE_RATE)
    parser.add_argument("--measured", action="store_true",
                        help="service rate is an empirical estimate supplied by --service-rate")
    parser.add_argument("--queue-depth", type=int, default=0)
    args = parser.parse_args()
    result = (early_spike_fallback(args.arrival_rps, args.queue_depth, service_rate=args.service_rate)
              if args.queue_depth else optimize_workers(args.arrival_rps, service_rate=args.service_rate))
    print(result)
