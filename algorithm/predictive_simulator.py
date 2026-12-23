
from pathlib import Path
import pandas as pd

# System configuration
WORKER_CAPACITY_RPS = 50
STARTUP_DELAY_SECONDS = 45

QUEUE_THRESHOLD = 10_000
EMERGENCY_WORKERS = 600
MIN_WORKERS = 20

FLASH_SALE_START = 50_400

# File paths
PROJECT_ROOT = Path(__file__).resolve().parent.parent

TRAFFIC_FILE = PROJECT_ROOT / "data" / "traffic_24h.csv"
DECISIONS_FILE = PROJECT_ROOT / "data" / "predictive_decisions.csv"
OUTPUT_FILE = PROJECT_ROOT / "data" / "predictive_simulation.csv"


def run_simulation():

    traffic = pd.read_csv(TRAFFIC_FILE)
    decisions = pd.read_csv(DECISIONS_FILE)

    # Map forecast timestamps to recommended worker counts.
    decision_map = dict(zip(
        decisions["future_second"].astype(int),
        decisions["recommended_workers"].astype(int)
    ))

    active_workers = MIN_WORKERS
    queued_requests = 0

    pending_change = None
    emergency_triggered = False
    emergency_activation_time = None

    results = []
    total_worker_seconds = 0

    for _, row in traffic.iterrows():

        timestamp = int(row["timestamp_seconds"])
        arrival_rps = float(row["actual_requests_per_second"])

        # 1. Apply scheduled worker changes after startup delay.
        if (
            pending_change is not None
            and timestamp >= pending_change["apply_at"]
        ):
            active_workers = pending_change["workers"]

            if pending_change["reason"] == "emergency":
                emergency_activation_time = timestamp

            pending_change = None

        # 2. Apply forecast-based recommendations.
        relative_second = timestamp - FLASH_SALE_START

        if (
            not emergency_triggered
            and relative_second >= 0
            and relative_second + 1 in decision_map
            and pending_change is None
        ):
            recommended_workers = decision_map[relative_second + 1]

            if recommended_workers != active_workers:
                pending_change = {
                    "apply_at": timestamp + STARTUP_DELAY_SECONDS,
                    "workers": recommended_workers,
                    "reason": "forecast"
                }

        # 3. Process incoming requests.
        arriving_requests = round(arrival_rps)

        processing_capacity = (
            active_workers * WORKER_CAPACITY_RPS
        )

        queued_requests += arriving_requests

        completed_requests = min(
            queued_requests,
            processing_capacity
        )

        queued_requests -= completed_requests

        # 4. Emergency fallback.
        if (
            queued_requests > QUEUE_THRESHOLD
            and not emergency_triggered
            and active_workers < EMERGENCY_WORKERS
        ):
            emergency_triggered = True

            pending_change = {
                "apply_at": timestamp + STARTUP_DELAY_SECONDS,
                "workers": EMERGENCY_WORKERS,
                "reason": "emergency"
            }

        # 5. Gradual scale-down.
        # Only scale down when there is no queued backlog.
        if (
            pending_change is None
            and queued_requests == 0
            and active_workers > MIN_WORKERS
        ):

            required_workers = max(
                MIN_WORKERS,
                int(arrival_rps / WORKER_CAPACITY_RPS) + 2
            )

            reduced_workers = max(
                required_workers,
                int(active_workers * 0.8)
            )

            if reduced_workers < active_workers:
                pending_change = {
                    "apply_at": timestamp + STARTUP_DELAY_SECONDS,
                    "workers": reduced_workers,
                    "reason": "scale_down"
                }

        pending_workers = 0
        if pending_change is not None and pending_change["workers"] > active_workers:
            pending_workers = pending_change["workers"] - active_workers
        provisioned_workers = active_workers + pending_workers
        total_worker_seconds += provisioned_workers

        # 6. Record simulation results.
        results.append({
            "timestamp_seconds": timestamp,
            "arrival_rps": arrival_rps,
            "arriving_requests": arriving_requests,
            "active_workers": active_workers,
            "pending_workers": pending_workers,
            "provisioned_workers": provisioned_workers,
            "worker_seconds": provisioned_workers,
            "completed_requests": completed_requests,
            "queued_requests": queued_requests
        })

    # 7. Save results.
    results_df = pd.DataFrame(results)

    results_df.to_csv(
        OUTPUT_FILE,
        index=False
    )

    # 8. Print performance statistics.
    print("\n========== PREDICTIVE SIMULATION ==========")

    print(
        "Total arriving requests:",
        results_df["arriving_requests"].sum()
    )

    print(
        "Total completed requests:",
        results_df["completed_requests"].sum()
    )

    print(
        "Maximum queue size:",
        results_df["queued_requests"].max()
    )

    print(
        "Requests remaining:",
        queued_requests
    )

    print(
        "Maximum active workers:",
        results_df["active_workers"].max()
    )

    print(
        "Average active workers:",
        round(results_df["active_workers"].mean(), 2)
    )
    print("Total provisioned worker-seconds:", total_worker_seconds)

    print(
        "Workers at end:",
        results_df["active_workers"].iloc[-1]
    )

    print(
        "Emergency fallback triggered:",
        emergency_triggered
    )

    print(
        "Emergency activation time:",
        emergency_activation_time
    )

    print("Output saved to:", OUTPUT_FILE)


if __name__ == "__main__":
    run_simulation()
