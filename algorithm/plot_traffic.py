
import pandas as pd
import matplotlib.pyplot as plt

# Load generated traffic
df = pd.read_csv("data/traffic_24h.csv")

# Convert seconds to hours
hours = df["timestamp_seconds"] / 3600

# Plot traffic
plt.figure(figsize=(12, 5))

plt.plot(
    hours,
    df["actual_requests_per_second"],
    label="Actual Traffic"
)

plt.xlabel("Time (hours)")
plt.ylabel("Requests per second")
plt.title("CE-439: 24-Hour Flash Sale Traffic")

plt.grid(True)
plt.legend()
plt.tight_layout()

plt.savefig("data/traffic_graph.png")
plt.show()

print("Traffic graph created successfully!")
