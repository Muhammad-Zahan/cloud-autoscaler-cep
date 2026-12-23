"""Replay the project's 90-second flash-sale ramp at a declared scale."""

from __future__ import annotations

import argparse
import csv
import json
import time
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen


def percentile(values: list[float], p: float) -> float | None:
    if not values:
        return None
    ordered = sorted(values)
    pos = (len(ordered) - 1) * p / 100
    lo, hi = int(pos), min(int(pos) + 1, len(ordered) - 1)
    return ordered[lo] + (ordered[hi] - ordered[lo]) * (pos - lo)


def post(url: str) -> tuple[int, float]:
    started = time.perf_counter()
    try:
        req = Request(url, method="POST")
        with urlopen(req, timeout=30) as response:
            response.read()
            status = response.status
    except HTTPError as exc:
        status = exc.code
        exc.read()
    except (URLError, TimeoutError, OSError):
        status = 0
    return status, (time.perf_counter() - started) * 1000


def main() -> None:
    project = Path(__file__).resolve().parents[1]
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--traffic", type=Path, default=project / "data" / "traffic_24h.csv")
    parser.add_argument("--start", type=int, default=50400,
                        help="sale-ramp start second from the project's forecaster")
    # Includes t=0 and t=90 so the full 90-second ramp endpoint is replayed.
    parser.add_argument("--duration", type=int, default=91)
    parser.add_argument("--scale", type=float, default=0.002,
                        help="0.002 maps the project's 25,000 RPS peak to 50 RPS")
    parser.add_argument("--url", default="http://localhost:5000/checkout")
    parser.add_argument("--output", type=Path, default=project / "data" / "live_replay_results.csv")
    args = parser.parse_args()
    if args.duration <= 0 or args.scale <= 0:
        parser.error("duration and scale must be positive")

    with args.traffic.open(newline="", encoding="utf-8-sig") as source:
        rows = {int(r["timestamp_seconds"]): float(r["actual_requests_per_second"])
                for r in csv.DictReader(source)
                if args.start <= int(r["timestamp_seconds"]) < args.start + args.duration}
    missing = [t for t in range(args.start, args.start + args.duration) if t not in rows]
    if missing:
        raise SystemExit(f"traffic file is missing {len(missing)} requested seconds; first missing: {missing[0]}")

    planned: list[tuple[int, float]] = []
    for offset in range(args.duration):
        rate = rows[args.start + offset] * args.scale
        count = round(rate)
        planned.extend((offset, rate) for _ in range(count))

    by_second: dict[int, list[tuple[int, float]]] = {i: [] for i in range(args.duration)}
    all_results: list[tuple[int, int, float]] = []
    wall_start = time.monotonic()
    future_map = {}
    with ThreadPoolExecutor(max_workers=50) as pool:
        for offset in range(args.duration):
            count = round(rows[args.start + offset] * args.scale)
            for index in range(count):
                due = wall_start + offset + (index + 0.5) / count
                remaining = due - time.monotonic()
                if remaining > 0:
                    time.sleep(remaining)
                future = pool.submit(post, args.url)
                future_map[future] = (offset, rows[args.start + offset] * args.scale)
        for future in as_completed(future_map):
            offset, scaled_rate = future_map[future]
            status, latency_ms = future.result()
            all_results.append((offset, status, latency_ms))
            by_second[offset].append((status, latency_ms))
    elapsed = time.monotonic() - wall_start

    args.output.parent.mkdir(parents=True, exist_ok=True)
    with args.output.open("w", newline="", encoding="utf-8") as dest:
        writer = csv.writer(dest)
        writer.writerow(["source_second", "source_rps", "scaled_rps", "attempted",
                         "accepted_2xx", "failed", "api_latency_p50_ms", "api_latency_p99_ms"])
        for offset in range(args.duration):
            results = by_second[offset]
            latencies = [ms for status, ms in results if 200 <= status < 300]
            accepted = sum(200 <= status < 300 for status, _ in results)
            writer.writerow([args.start + offset, rows[args.start + offset],
                             rows[args.start + offset] * args.scale, len(results), accepted,
                             len(results) - accepted, percentile(latencies, 50), percentile(latencies, 99)])

    attempts = len(all_results)
    accepted = sum(200 <= status < 300 for _, status, _ in all_results)
    failures = attempts - accepted
    all_latency = [latency for _, _, latency in all_results]
    summary = {
        "sale_start_second": args.start,
        "duration_seconds": args.duration,
        "scale": args.scale,
        "peak_source_rps": max(rows.values()),
        "peak_scaled_rps": max(rows.values()) * args.scale,
        "attempted": attempts,
        "accepted_2xx": accepted,
        "failed_or_no_response": failures,
        "failed_percent": 100 * failures / attempts if attempts else None,
        "wall_seconds": elapsed,
        "api_response_latency_p50_ms": percentile(all_latency, 50),
        "api_response_latency_p99_ms": percentile(all_latency, 99),
        "api_response_latency_p999_ms": percentile(all_latency, 99.9),
        "results_csv": str(args.output),
        "note": "API response latency is enqueue latency; use worker request_e2e_seconds for end-to-end SLO latency."
    }
    print(json.dumps(summary, indent=2))


if __name__ == "__main__":
    main()
