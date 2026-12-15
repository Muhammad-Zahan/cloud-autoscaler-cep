
from algorithm.mmc import calculate_mmc

SERVICE_RATE = 50
MIN_WORKERS = 15
MAX_WORKERS = 1000
MAX_WAIT_SECONDS = 0.1
WORKER_COST_PER_SECOND = 1.0


def optimize_workers(predicted_rps):

    if predicted_rps < 0:
        raise ValueError("Traffic cannot be negative.")

    for workers in range(MIN_WORKERS, MAX_WORKERS + 1):

        result = calculate_mmc(
            arrival_rate=predicted_rps,
            service_rate=SERVICE_RATE,
            workers=workers
        )

        if not result["stable"]:
            continue

        if result["average_wait_seconds"] <= MAX_WAIT_SECONDS:

            return {
                "predicted_rps": predicted_rps,
                "workers": workers,
                "utilisation": result["utilisation"],
                "probability_wait": result["probability_wait"],
                "average_wait_seconds": result["average_wait_seconds"],
                "estimated_cost": workers * WORKER_COST_PER_SECOND
            }

    raise RuntimeError("No suitable worker count found.")


if __name__ == "__main__":

    prediction = 25000

    result = optimize_workers(prediction)

    print("Worker Optimisation Result")
    print("Predicted traffic:", prediction)
    print("Recommended workers:", result["workers"])
    print("Utilisation:", result["utilisation"])
    print("Average waiting time:", result["average_wait_seconds"])
    print("Estimated cost:", result["estimated_cost"])
