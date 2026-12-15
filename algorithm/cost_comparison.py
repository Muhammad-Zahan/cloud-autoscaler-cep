
from pathlib import Path
import pandas as pd

PROJECT_ROOT = Path(__file__).resolve().parent.parent

REACTIVE_FILE = PROJECT_ROOT / "data" / "simulation_results.csv"
PREDICTIVE_FILE = PROJECT_ROOT / "data" / "predictive_simulation.csv"

WORKER_COST_PER_SECOND = 1.0

reactive = pd.read_csv(REACTIVE_FILE)
predictive = pd.read_csv(PREDICTIVE_FILE)

reactive_cost = (
    reactive["active_workers"].sum() * WORKER_COST_PER_SECOND
)

predictive_cost = (
    predictive["active_workers"].sum() * WORKER_COST_PER_SECOND
)

savings = reactive_cost - predictive_cost

savings_percentage = (
    savings / reactive_cost
) * 100 if reactive_cost > 0 else 0

print("========== WORKER COST COMPARISON ==========")
print(f"Reactive worker cost: {reactive_cost:.2f}")
print(f"Predictive worker cost: {predictive_cost:.2f}")
print(f"Cost savings: {savings:.2f}")
print(f"Cost savings percentage: {savings_percentage:.2f}%")
