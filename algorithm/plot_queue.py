
from pathlib import Path
import pandas as pd
import matplotlib.pyplot as plt

PROJECT_ROOT = Path(__file__).resolve().parent.parent

INPUT_FILE = PROJECT_ROOT / "data" / "simulation_results.csv"
OUTPUT_FILE = PROJECT_ROOT / "data" / "queue_graph.png"

df = pd.read_csv(INPUT_FILE)

plt.figure(figsize=(12, 6))

plt.plot(
    df["timestamp_seconds"] / 3600,
    df["queued_requests"]
)

plt.xlabel("Time (hours)")
plt.ylabel("Requests waiting in queue")
plt.title("Reactive Autoscaler - Request Queue Over 24 Hours")
plt.grid(True)

plt.tight_layout()
plt.savefig(OUTPUT_FILE, dpi=150)

print("Queue graph saved to:", OUTPUT_FILE)

plt.show()

