"""Compare deployment worker-time and, optionally, a supplied USD rate."""

from __future__ import annotations

import argparse
from pathlib import Path

import pandas as pd


def _summary(frame: pd.DataFrame, worker_frame: pd.DataFrame, name: str,
             usd_per_worker_hour: float | None, environment_spend_usd: float) -> dict[str, float | str]:
    worker_column = "provisioned_workers" if "provisioned_workers" in worker_frame else "active_workers"
    if worker_column not in worker_frame:
        raise ValueError(f"{name}: expected provisioned_workers or active_workers")
    if "completed_requests" not in frame:
        raise ValueError(f"{name}: completed_requests column is required")
    if len(frame) != len(worker_frame):
        raise ValueError(f"{name}: request and worker-time files have different row counts")
    worker_seconds = float(worker_frame[worker_column].sum())
    completed = float(frame["completed_requests"].sum())
    worker_hours = worker_seconds / 3600
    worker_hours_per_million = worker_hours / completed * 1_000_000 if completed else float("nan")
    actual_spend_per_million = environment_spend_usd / completed * 1_000_000 if completed else float("nan")
    modelled_worker_cost = worker_hours * usd_per_worker_hour if usd_per_worker_hour is not None else float("nan")
    modelled_cost_per_million = (modelled_worker_cost / completed * 1_000_000
                                 if completed and usd_per_worker_hour is not None else float("nan"))
    return {"approach": name, "worker_seconds": worker_seconds, "worker_hours": worker_hours,
            "completed_requests": completed, "worker_hours_per_million_requests": worker_hours_per_million,
            "modelled_worker_cost_usd": modelled_worker_cost,
            "modelled_worker_cost_usd_per_million": modelled_cost_per_million,
            "actual_environment_spend_usd": environment_spend_usd,
            "actual_spend_usd_per_million": actual_spend_per_million}


def compare(reactive_csv: Path, predictive_csv: Path,
            usd_per_worker_hour: float | None = None,
            environment_spend_usd: float = 0.0,
            reactive_workers_csv: Path | None = None) -> pd.DataFrame:
    if usd_per_worker_hour is not None and usd_per_worker_hour < 0:
        raise ValueError("USD per worker-hour must not be negative")
    if environment_spend_usd < 0:
        raise ValueError("environment spend must not be negative")
    reactive = pd.read_csv(reactive_csv)
    reactive_workers = pd.read_csv(reactive_workers_csv) if reactive_workers_csv else reactive
    predictive = pd.read_csv(predictive_csv)
    rows = [
        _summary(reactive, reactive_workers, "reactive", usd_per_worker_hour, environment_spend_usd),
        _summary(predictive, predictive, "predictive", usd_per_worker_hour, environment_spend_usd),
    ]
    table = pd.DataFrame(rows)
    reactive_hours = float(table.loc[table.approach == "reactive", "worker_hours"].iloc[0])
    predictive_hours = float(table.loc[table.approach == "predictive", "worker_hours"].iloc[0])
    table["predictive_worker_time_savings_percent"] = (
        (reactive_hours - predictive_hours) / reactive_hours * 100 if reactive_hours else float("nan")
    )
    return table


def main() -> None:
    root = Path(__file__).resolve().parent.parent
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--reactive", type=Path, default=root / "data" / "simulation_results.csv")
    parser.add_argument("--predictive", type=Path, default=root / "data" / "predictive_simulation.csv")
    parser.add_argument("--reactive-workers", type=Path, default=root / "data" / "reactive_baseline.csv",
                        help="file containing provisioned worker counts, including cold-starting pods")
    parser.add_argument("--usd-per-worker-hour", type=float,
                        help="optional rate supplied from a real VM/container price source")
    parser.add_argument("--environment-spend-usd", type=float, default=0.0,
                        help="direct test-environment spend; local kind default is zero cloud spend")
    parser.add_argument("--output", type=Path, default=root / "data" / "cost_report.csv")
    args = parser.parse_args()
    result = compare(args.reactive, args.predictive, args.usd_per_worker_hour,
                     args.environment_spend_usd, args.reactive_workers)
    args.output.parent.mkdir(parents=True, exist_ok=True)
    result.to_csv(args.output, index=False)
    print(result.to_string(index=False))
    print(f"Saved: {args.output}")
    print("USD worker-cost columns are NaN unless --usd-per-worker-hour is supplied.")


if __name__ == "__main__":
    main()
