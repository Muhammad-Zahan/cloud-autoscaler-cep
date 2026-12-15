
from pathlib import Path
import pandas as pd

PROJECT_ROOT = Path(__file__).resolve().parent.parent

REACTIVE_FILE = PROJECT_ROOT / "data" / "simulation_results.csv"
PREDICTIVE_FILE = PROJECT_ROOT / "data" / "predictive_simulation.csv"

OUTPUT_FILE = PROJECT_ROOT / "data" / "baseline_comparison.csv"


def compare_baselines():
    reactive = pd.read_csv(REACTIVE_FILE)
    predictive = pd.read_csv(PREDICTIVE_FILE)

    comparison = pd.DataFrame({
        "approach": ["Reactive", "Predictive"],

        "total_completed_requests": [
            reactive["completed_requests"].sum(),
            predictive["completed_requests"].sum()
        ],

        "maximum_queue": [
            reactive["queued_requests"].max(),
            predictive["queued_requests"].max()
        ],

        "remaining_queue": [
            reactive["queued_requests"].iloc[-1],
            predictive["queued_requests"].iloc[-1]
        ]
    })

    comparison.to_csv(OUTPUT_FILE, index=False)

    print("\nBaseline comparison:")
    print(comparison.to_string(index=False))

    print("\nResults saved to:", OUTPUT_FILE)


if __name__ == "__main__":
    compare_baselines()
