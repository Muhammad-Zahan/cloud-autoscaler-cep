"""Compare theoretical throughput with recorded load-test evidence."""

from __future__ import annotations

import argparse
import csv
from pathlib import Path


def main() -> None:
    root = Path(__file__).resolve().parent.parent
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--workers", type=int, default=2)
    parser.add_argument("--work-ms", type=float, default=20.0)
    parser.add_argument("--observed-lower-bound-rps", type=float, default=62.0,
                        help="earlier prefetch-10 run observed 62 req/s, not a proven saturation limit")
    parser.add_argument("--output", type=Path, default=root / "data" / "sizing_analysis.csv")
    args = parser.parse_args()
    if args.workers < 1 or args.work_ms <= 0 or args.observed_lower_bound_rps <= 0:
        parser.error("worker count and rates must be positive")
    theoretical_per_worker = 1000 / args.work_ms
    theoretical_total = args.workers * theoretical_per_worker
    observed_total = args.observed_lower_bound_rps
    rows = [
        {"quantity": "theoretical per-worker service rate from work time", "value": theoretical_per_worker,
         "unit": "requests/second", "status": "theoretical; 20 ms service time"},
        {"quantity": "theoretical aggregate service rate", "value": theoretical_total,
         "unit": "requests/second", "status": "theoretical; assumes workers are independent"},
        {"quantity": "observed aggregate throughput lower bound", "value": observed_total,
         "unit": "requests/second", "status": "observed in prior run; not a saturation measurement"},
        {"quantity": "observed lower bound divided by theoretical aggregate", "value": observed_total / theoretical_total,
         "unit": "ratio", "status": "not a measured capacity ratio because observed run may be sender-limited"},
        {"quantity": "theoretical minus observed lower bound", "value": theoretical_total - observed_total,
         "unit": "requests/second", "status": "gap to investigate; not proof of worker inefficiency"},
    ]
    args.output.parent.mkdir(parents=True, exist_ok=True)
    with args.output.open("w", newline="", encoding="utf-8") as dest:
        writer = csv.DictWriter(dest, fieldnames=rows[0].keys())
        writer.writeheader()
        writer.writerows(rows)
    print(f"workers={args.workers}; theoretical={theoretical_total:.1f} req/s; observed lower bound={observed_total:.1f} req/s")
    print("The earlier load test was not a clean saturation test; the sender took 10.5 s of a 16.1 s run.")
    print(f"Saved: {args.output}")


if __name__ == "__main__":
    main()
