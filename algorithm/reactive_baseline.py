
import math
from pathlib import Path

import pandas as pd

# ==========================================
# CE-439: Reactive CPU Threshold Autoscaler
# ==========================================

# System configuration
WORKER_CAPACITY_RPS = 50       # 20 ms per request
CPU_SCALE_UP = 0.70            # 70% CPU threshold
CPU_SCALE_DOWN = 0.30           # 30% CPU threshold

MIN_WORKERS = 15
MAX_WORKERS = 1000
COLD_START_SECONDS = 45

SCALE_DOWN_WINDOW = 60

# File locations
PROJECT_ROOT = Path(__file__).resolve().parent.parent
INPUT_FILE = PROJECT_ROOT / "data" / "traffic_24h.csv"
OUTPUT_FILE = PROJECT_ROOT / "data" / "reactive_baseline.csv"


def run_reactive_baseline():

    # Load traffic dataset
    traffic_df = pd.read_csv(INPUT_FILE)

    traffic = traffic_df["actual_requests_per_second"].to_numpy()

    # Initial system state
    active_workers = MIN_WORKERS
    pending_workers = []

    low_cpu_seconds = 0

    results = []
    total_worker_seconds = 0

    # Simulate one second at a time
    for second, arrival_rate in enumerate(traffic):

        # Activate workers whose cold start has finished
        newly_ready = [
            item for item in pending_workers
            if item[0] <= second
        ]

        for ready_time, count in newly_ready:
            active_workers += count

        pending_workers = [
            item for item in pending_workers
            if item[0] > second
        ]

        # Estimate CPU utilisation
        cpu_utilisation = arrival_rate / (
            active_workers * WORKER_CAPACITY_RPS
        )

        cpu_utilisation = min(cpu_utilisation, 1.0)

        pending_count = sum(
            count for ready_time, count in pending_workers
        )

        # ----------------------------------
        # SCALE UP: CPU exceeds 70%
        # ----------------------------------

        if cpu_utilisation > CPU_SCALE_UP:

            target_workers = math.ceil(
                arrival_rate /
                (WORKER_CAPACITY_RPS * CPU_SCALE_UP)
            )

            target_workers = min(
                target_workers, MAX_WORKERS
            )

            additional_workers = max(
                0,
                target_workers - active_workers - pending_count
            )

            if additional_workers > 0:
                ready_time = second + COLD_START_SECONDS

                pending_workers.append(
                    (ready_time, additional_workers)
                )

            low_cpu_seconds = 0

        # ----------------------------------
        # SCALE DOWN: CPU stays below 30%
        # ----------------------------------

        elif cpu_utilisation < CPU_SCALE_DOWN:

            low_cpu_seconds += 1

            if low_cpu_seconds >= SCALE_DOWN_WINDOW:

                if active_workers > MIN_WORKERS:
                    active_workers -= 1

                low_cpu_seconds = 0

        else:
            low_cpu_seconds = 0

        # Track provisioned workers, including
        # workers currently starting up.
        provisioned_workers = (
            active_workers +
            sum(count for _, count in pending_workers)
        )

        total_worker_seconds += provisioned_workers

        # Record simulation results
        results.append({
            "timestamp_seconds": second,
            "arrival_rps": arrival_rate,
            "active_workers": active_workers,
            "pending_workers": sum(
                count for _, count in pending_workers
            ),
            "provisioned_workers": provisioned_workers,
            "cpu_utilisation": cpu_utilisation,
            "worker_seconds": provisioned_workers
        })

    # Save simulation output
    results_df = pd.DataFrame(results)

    OUTPUT_FILE.parent.mkdir(
        parents=True, exist_ok=True
    )

    results_df.to_csv(OUTPUT_FILE, index=False)

    # Display results
    print("\nCE-439 Reactive Baseline Completed")
    print("----------------------------------")

    print(f"Simulation duration: {len(traffic)} seconds")

    print(
        f"Maximum active workers: "
        f"{results_df['active_workers'].max()}"
    )

    print(
        f"Maximum provisioned workers: "
        f"{results_df['provisioned_workers'].max()}"
    )

    print(
        f"Total worker-seconds: "
        f"{total_worker_seconds}"
    )

    print(
        f"Average CPU utilisation: "
        f"{results_df['cpu_utilisation'].mean():.2%}"
    )

    print(f"Output saved to: {OUTPUT_FILE}")


if __name__ == "__main__":
    run_reactive_baseline()
