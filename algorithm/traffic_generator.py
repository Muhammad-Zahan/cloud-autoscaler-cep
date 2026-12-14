

import numpy as np
import pandas as pd
from pathlib import Path

# ==========================================
# CE-439: 24-Hour Flash Sale Traffic Generator
# ==========================================

# Simulation settings
DURATION_SECONDS = 24 * 60 * 60
INITIAL_RPS = 500
PEAK_RPS = 25_000
RAMP_DURATION = 90
HOLD_DURATION = 300
RANDOM_SEED = 42

# Reproducible random traffic
rng = np.random.default_rng(RANDOM_SEED)

# Generate one data point per second
seconds = np.arange(DURATION_SECONDS)

# Normal daily traffic pattern
daily_pattern = (
    500
    + 100 * np.sin(2 * np.pi * seconds / DURATION_SECONDS)
    + 40 * np.sin(4 * np.pi * seconds / DURATION_SECONDS)
)

# Add small random fluctuations
noise = rng.normal(0, 15, DURATION_SECONDS)

traffic = np.maximum(0, daily_pattern + noise)

# Flash sale starts at 14:00 (simulation time)
sale_start = 14 * 60 * 60

# Ramp from 500 to 25,000 requests/second in 90 seconds
ramp_end = sale_start + RAMP_DURATION

ramp = np.linspace(
    INITIAL_RPS,
    PEAK_RPS,
    RAMP_DURATION + 1
)

traffic[sale_start:ramp_end + 1] = ramp

# Maintain peak traffic for 5 minutes
hold_end = ramp_end + HOLD_DURATION

traffic[ramp_end:hold_end + 1] = PEAK_RPS

# Gradually return to normal traffic
cooldown_duration = 120
cooldown_end = hold_end + cooldown_duration

cooldown = np.linspace(
    PEAK_RPS,
    INITIAL_RPS,
    cooldown_duration + 1
)

traffic[hold_end:cooldown_end + 1] = cooldown

# Create output dataset
df = pd.DataFrame({
    "timestamp_seconds": seconds,
    "actual_requests_per_second": np.round(traffic, 2)
})

# Save CSV in the project's data directory
project_root = Path(__file__).resolve().parent.parent
data_dir = project_root / "data"
data_dir.mkdir(parents=True, exist_ok=True)

output_file = data_dir / "traffic_24h.csv"
df.to_csv(output_file, index=False)

# Display summary
print("CE-439 Traffic Generator completed!")
print("------------------------------------")
print(f"Simulation duration: {DURATION_SECONDS} seconds")
print(f"Total records: {len(df)}")
print(f"Initial traffic: {INITIAL_RPS} requests/second")
print(f"Peak traffic: {df['actual_requests_per_second'].max():.2f}")
print(f"Flash sale starts: {sale_start} seconds")
print(f"Ramp duration: {RAMP_DURATION} seconds")
print(f"Output file: {output_file}")
