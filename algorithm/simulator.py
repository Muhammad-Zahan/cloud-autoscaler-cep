
from pathlib import Path
import pandas as pd

# Each worker can process 50 requests per second.
WORKER_CAPACITY_RPS = 50

# Project folders and files
PROJECT_ROOT = Path(__file__).resolve().parent.parent

INPUT_FILE = PROJECT_ROOT / "data" / "reactive_baseline.csv"
OUTPUT_FILE = PROJECT_ROOT / "data" / "simulation_results.csv"


def run_simulation():
    # Read the traffic and worker information
    df = pd.read_csv(INPUT_FILE)

    # Start with an empty request queue
    queued_requests = 0

    results = []

    # Replay the traffic one second at a time
    for _, row in df.iterrows():

        arrival_rps = row["arrival_rps"]
        active_workers = row["active_workers"]

        # Number of requests arriving during this second
        arriving_requests = round(arrival_rps)

        # Total processing capacity of active workers
        processing_capacity = (
            active_workers * WORKER_CAPACITY_RPS
        )

        # Add new requests to the queue
        queued_requests += arriving_requests

        # Process as many requests as the workers can handle
        completed_requests = min(
            queued_requests,
            processing_capacity
        )

        # Remove completed requests from the queue
        queued_requests -= completed_requests

        # Save the results for this second
        results.append({
            "timestamp_seconds": row["timestamp_seconds"],
            "arrival_rps": arrival_rps,
            "active_workers": active_workers,
            "arriving_requests": arriving_requests,
            "completed_requests": completed_requests,
            "queued_requests": queued_requests
        })

    # Convert results into a DataFrame
    results_df = pd.DataFrame(results)

    # Save the simulation output
    results_df.to_csv(OUTPUT_FILE, index=False)

    # Display a short summary
    print("Simulation completed successfully.")
    print("Total arriving requests:", results_df["arriving_requests"].sum())
    print("Total completed requests:", results_df["completed_requests"].sum())
    print("Requests remaining in queue:", queued_requests)
    print("Output saved to:", OUTPUT_FILE)


if __name__ == "__main__":
    run_simulation()
