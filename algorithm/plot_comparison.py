
from pathlib import Path
import pandas as pd
import matplotlib.pyplot as plt

PROJECT_ROOT = Path(__file__).resolve().parent.parent

INPUT_FILE = PROJECT_ROOT / "data" / "baseline_comparison.csv"
OUTPUT_FILE = PROJECT_ROOT / "data" / "baseline_comparison_graph.png"


def plot_comparison():
    df = pd.read_csv(INPUT_FILE)

    metrics = [
        "total_completed_requests",
        "maximum_queue",
        "remaining_queue"
    ]

    titles = [
        "Total Completed Requests",
        "Maximum Queue Size",
        "Remaining Queue"
    ]

    for metric, title in zip(metrics, titles):
        plt.figure(figsize=(8, 5))

        plt.bar(df["approach"], df[metric])

        plt.title(title)
        plt.ylabel("Number of Requests")
        plt.xlabel("Autoscaling Approach")

        plt.tight_layout()

        filename = OUTPUT_FILE.with_name(
            metric + "_comparison.png"
        )

        plt.savefig(filename)
        plt.close()

        print("Graph saved:", filename)


if __name__ == "__main__":
    plot_comparison()
