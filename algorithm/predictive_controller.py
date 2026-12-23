
from pathlib import Path
import pandas as pd

from algorithm.optimizer import optimize_workers

PROJECT_ROOT = Path(__file__).resolve().parent.parent

INPUT_FILE = PROJECT_ROOT / "data" / "forecast_results.csv"
OUTPUT_FILE = PROJECT_ROOT / "data" / "predictive_decisions.csv"


def run_controller():
    forecasts = pd.read_csv(INPUT_FILE)

    decisions = []

    for _, row in forecasts.iterrows():
        predicted_rps = float(row["predicted_rps"])

        result = optimize_workers(predicted_rps)

        decisions.append({
            "future_second": row["future_second"],
            "predicted_rps": predicted_rps,
            "recommended_workers": result["workers"],
            "utilisation": result["utilisation"],
            "average_wait_seconds": result["average_wait_seconds"],
            "response_p99_seconds": result["response_p99_seconds"],
            "estimated_cost_units_per_second": result["estimated_cost_units_per_second"]
        })

    results_df = pd.DataFrame(decisions)
    results_df.to_csv(OUTPUT_FILE, index=False)

    print("Predictive controller completed.")
    print("Forecast observations:", len(results_df))
    print("Maximum recommended workers:",
          results_df["recommended_workers"].max())
    print("Minimum recommended workers:",
          results_df["recommended_workers"].min())
    print("Output saved to:", OUTPUT_FILE)


if __name__ == "__main__":
    run_controller()
