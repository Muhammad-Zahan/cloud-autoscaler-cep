
from pathlib import Path
import pandas as pd

WORKER_CAPACITY_RPS = 50

PROJECT_ROOT = Path(__file__).resolve().parent.parent

TRAFFIC_FILE = PROJECT_ROOT / "data" / "traffic_24h.csv"
DECISIONS_FILE = PROJECT_ROOT / "data" / "predictive_decisions.csv"
OUTPUT_FILE = PROJECT_ROOT / "data" / "predictive_simulation.csv"


def run_simulation():
    traffic = pd.read_csv(TRAFFIC_FILE)
    decisions = pd.read_csv(DECISIONS_FILE)

    # Use the recommended worker count for each forecast second.
    worker_counts = decisions["recommended_workers"].tolist()

    queued_requests = 0
    results = []

    for index, row in traffic.iterrows():
        arrival_rps = row["actual_requests_per_second"]

        # Use the last available recommendation after the forecast ends.
        decision_index = min(index, len(worker_counts) - 1)
        active_workers = worker_counts[decision_index]

        arriving_requests = round(arrival_rps)
        processing_capacity = active_workers * WORKER_CAPACITY_RPS

        queued_requests += arriving_requests
        completed_requests = min(queued_requests, processing_capacity)
        queued_requests -= completed_requests

        results.append({
            "timestamp_seconds": row["timestamp_seconds"],
            "arrival_rps": arrival_rps,
            "active_workers": active_workers,
            "completed_requests": completed_requests,
            "queued_requests": queued_requests
        })

    results_df = pd.DataFrame(results)
    results_df.to_csv(OUTPUT_FILE, index=False)

    print("Predictive simulation completed.")
    print("Total arriving requests:", round(
        results_df["arrival_rps"].sum()
    ))
    print("Total completed requests:",
          results_df["completed_requests"].sum())
    print("Maximum queue size:",
          results_df["queued_requests"].max())
    print("Requests remaining:",
          queued_requests)
    print("Output saved to:", OUTPUT_FILE)


if __name__ == "__main__":
    run_simulation()
