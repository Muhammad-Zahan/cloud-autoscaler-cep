
from pathlib import Path
import pandas as pd
import matplotlib.pyplot as plt

PROJECT_ROOT = Path(__file__).resolve().parent.parent

REACTIVE_FILE = PROJECT_ROOT / "data" / "simulation_results.csv"
PREDICTIVE_FILE = PROJECT_ROOT / "data" / "predictive_simulation.csv"
OUTPUT_FILE = PROJECT_ROOT / "data" / "queue_comparison.png"

reactive = pd.read_csv(REACTIVE_FILE)
predictive = pd.read_csv(PREDICTIVE_FILE)

start_time = 50390
end_time = 51000

reactive = reactive[
    (reactive["timestamp_seconds"] >= start_time) &
    (reactive["timestamp_seconds"] <= end_time)
]

predictive = predictive[
    (predictive["timestamp_seconds"] >= start_time) &
    (predictive["timestamp_seconds"] <= end_time)
]

plt.figure(figsize=(12, 6))

plt.plot(
    reactive["timestamp_seconds"],
    reactive["queued_requests"],
    label="Reactive baseline"
)

plt.plot(
    predictive["timestamp_seconds"],
    predictive["queued_requests"],
    label="Predictive autoscaler with fallback"
)

plt.xlabel("Time (seconds)")
plt.ylabel("Queued requests")
plt.title("Queue Comparison During Flash Sale")
plt.legend()
plt.grid(True)
plt.tight_layout()

plt.savefig(OUTPUT_FILE, dpi=150)
plt.show()

print("Graph saved to:", OUTPUT_FILE)
print("Reactive maximum queue:", reactive["queued_requests"].max())
print("Predictive maximum queue:", predictive["queued_requests"].max())
reactive_max = reactive["queued_requests"].max()
predictive_max = predictive["queued_requests"].max()

reduction = ((reactive_max - predictive_max) / reactive_max) * 100

print(f"Queue reduction: {reduction:.2f}%")