"""Relate forecast error to modelled p99 SLO failures on the sale ramp.

Outputs are M/M/c estimates using an explicitly supplied per-worker service
rate. They are simulation evidence, not measured application latency.
"""

from __future__ import annotations

import argparse
from pathlib import Path

import pandas as pd

from algorithm.mmc import calculate_mmc


def analyse(root: Path, service_rate: float, target_p99_seconds: float) -> pd.DataFrame:
    forecast = pd.read_csv(root / "data" / "forecast_results.csv")
    decisions = pd.read_csv(root / "data" / "predictive_decisions.csv")
    traffic = pd.read_csv(root / "data" / "traffic_24h.csv")
    actual_by_time = dict(zip(traffic.timestamp_seconds.astype(int), traffic.actual_requests_per_second))
    worker_by_future = dict(zip(decisions.future_second.astype(int), decisions.recommended_workers.astype(int)))

    rows = []
    sale_start = 50_400
    for item in forecast.itertuples(index=False):
        future_second = int(item.future_second)
        timestamp = sale_start + future_second - 1
        if timestamp not in actual_by_time or future_second not in worker_by_future:
            continue
        predicted = float(item.predicted_rps)
        actual = float(actual_by_time[timestamp])
        workers = int(worker_by_future[future_second])
        modeled = calculate_mmc(actual, service_rate, workers)
        p99 = modeled.get("response_p99_seconds", float("inf"))
        error = predicted - actual
        rows.append({
            "timestamp_seconds": timestamp,
            "future_second": future_second,
            "forecast_rps": predicted,
            "actual_rps": actual,
            "forecast_error_rps": error,
            "absolute_error_rps": abs(error),
            "absolute_percentage_error": abs(error) / actual if actual else 0.0,
            "recommended_workers": workers,
            "mmc_modeled_response_p99_seconds": p99,
            "p99_slo_violation": int(p99 >= target_p99_seconds),
            "unstable": int(not modeled["stable"]),
        })
    return pd.DataFrame(rows)


def main() -> None:
    root = Path(__file__).resolve().parent.parent
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--service-rate", type=float, default=31.0,
                        help="per-worker lower-bound estimate: 62 aggregate req/s / 2 workers")
    parser.add_argument("--target-p99-ms", type=float, default=300.0)
    parser.add_argument("--output", type=Path, default=root / "data" / "forecast_slo_analysis.csv")
    args = parser.parse_args()
    if args.service_rate <= 0 or args.target_p99_ms <= 0:
        parser.error("service rate and p99 target must be positive")
    result = analyse(root, args.service_rate, args.target_p99_ms / 1000)
    args.output.parent.mkdir(parents=True, exist_ok=True)
    result.to_csv(args.output, index=False)
    if result.empty:
        raise SystemExit("No aligned forecast, decision, and traffic samples were found")
    print(f"Ramp observations: {len(result)}")
    print(f"MAE RPS: {result.absolute_error_rps.mean():.2f}")
    print(f"MAPE: {result.absolute_percentage_error.mean():.2%}")
    print(f"Modelled p99 SLO violation seconds: {int(result.p99_slo_violation.sum())}/{len(result)}")
    print(f"Modelled unstable seconds: {int(result.unstable.sum())}/{len(result)}")
    print(f"Saved: {args.output}")
    print("Interpretation: M/M/c estimate with the supplied service-rate assumption; not live measured latency.")


if __name__ == "__main__":
    main()
