
import numpy as np
import pandas as pd
from pathlib import Path

# Project paths
PROJECT_ROOT = Path(__file__).resolve().parent.parent

INPUT_FILE = PROJECT_ROOT / "data" / "traffic_24h.csv"
OUTPUT_FILE = PROJECT_ROOT / "data" / "forecast_results.csv"

# Holt-Winters parameters
ALPHA = 0.3
BETA = 0.1
GAMMA = 0.2

# One hour of traffic observations
SEASON_LENGTH = 3600


def holt_winters_forecast(data, horizon):
    """
    Additive Holt-Winters forecasting algorithm.
    """

    data = np.asarray(data, dtype=float)

    if len(data) < 2 * SEASON_LENGTH:
        raise ValueError("At least two seasons of data are required.")

    # Initial level and trend
    level = np.mean(data[:SEASON_LENGTH])

    trend = (
        np.mean(data[SEASON_LENGTH:2 * SEASON_LENGTH])
        - level
    ) / SEASON_LENGTH

    # Initial seasonal values
    seasonal = data[:SEASON_LENGTH] - level

    # Update level, trend and seasonality
    for t in range(SEASON_LENGTH, len(data)):

        seasonal_index = t % SEASON_LENGTH

        previous_level = level

        level = (
            ALPHA * (data[t] - seasonal[seasonal_index])
            + (1 - ALPHA) * (level + trend)
        )

        trend = (
            BETA * (level - previous_level)
            + (1 - BETA) * trend
        )

        seasonal[seasonal_index] = (
            GAMMA * (data[t] - level)
            + (1 - GAMMA) * seasonal[seasonal_index]
        )

    # Forecast future traffic
    forecasts = []

    for step in range(1, horizon + 1):
        seasonal_index = (len(data) + step - 1) % SEASON_LENGTH

        prediction = (
            level + step * trend + seasonal[seasonal_index]
        )

        forecasts.append(max(0, prediction))

    return np.array(forecasts)


def main():

    df = pd.read_csv(INPUT_FILE)

    traffic = df["actual_requests_per_second"].to_numpy()

    # Forecast the next 90 seconds
    forecast = holt_winters_forecast(
        traffic,
        horizon=90
    )

    results = pd.DataFrame({
        "future_second": np.arange(1, 91),
        "predicted_rps": np.round(forecast, 2)
    })

    results.to_csv(OUTPUT_FILE, index=False)

    print("Holt-Winters forecasting completed.")
    print("Average predicted RPS:", round(forecast.mean(), 2))
    print("Maximum predicted RPS:", round(forecast.max(), 2))
    print("Forecast saved to:", OUTPUT_FILE)


if __name__ == "__main__":
    main()
