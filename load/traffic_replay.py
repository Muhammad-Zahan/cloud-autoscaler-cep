"""Replay the project's 90-second flash-sale ramp at a declared scale."""

from __future__ import annotations

import argparse
import csv
import json
import subprocess
import sys
import threading
import time
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path
from urllib.error import HTTPError, URLError
from urllib.parse import urlencode
from urllib.request import Request, urlopen

PROJECT_ROOT = Path(__file__).resolve().parents[1]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from algorithm.statistics import latency_summary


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


def endpoint_ready(url: str) -> bool:
    try:
        with urlopen(url, timeout=1) as response:
            return response.status == 200
    except Exception:
        return False


def ensure_port_forward(service: str, local_port: int, remote_port: int,
                        probe_url: str) -> subprocess.Popen | None:
    if endpoint_ready(probe_url):
        return None
    proc = subprocess.Popen(
        ["kubectl", "port-forward", f"service/{service}", f"{local_port}:{remote_port}"],
        stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
    )
    deadline = time.monotonic() + 20
    while time.monotonic() < deadline:
        if endpoint_ready(probe_url):
            return proc
        if proc.poll() is not None:
            break
        time.sleep(0.5)
    proc.terminate()
    proc.wait(timeout=5)
    raise RuntimeError(f"Could not port-forward service/{service}; check kubectl and the service")


def prometheus_p99_ms(base_url: str) -> float | None:
    query = "1000 * histogram_quantile(0.99, sum by (le) (rate(request_e2e_seconds_bucket[30s])))"
    url = f"{base_url.rstrip('/')}/api/v1/query?{urlencode({'query': query})}"
    with urlopen(url, timeout=3) as response:
        payload = json.load(response)
    rows = payload.get("data", {}).get("result", [])
    return float(rows[0]["value"][1]) if rows else None


def metric_sampler(base_url: str, stop: threading.Event,
                   samples: list[tuple[float, float]], errors: list[str]) -> None:
    while not stop.wait(5):
        try:
            value = prometheus_p99_ms(base_url)
            if value is not None:
                samples.append((time.time(), value))
        except Exception as exc:
            errors.append(str(exc))


def wait_for_queue_drain(timeout_seconds: float = 300.0) -> tuple[bool, int | None]:
    deadline = time.monotonic() + timeout_seconds
    last_count = None
    while time.monotonic() < deadline:
        result = subprocess.run(
            ["kubectl", "exec", "deployment/rabbitmq", "--", "rabbitmqctl", "-q",
             "list_queues", "name", "messages"],
            text=True, capture_output=True,
        )
        if result.returncode == 0:
            for line in result.stdout.splitlines():
                parts = line.split()
                if parts and parts[0] == "requests":
                    last_count = int(parts[1])
                    if last_count == 0:
                        return True, 0
                    break
        time.sleep(2)
    return False, last_count


def main() -> None:
    project = PROJECT_ROOT
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--traffic", type=Path, default=project / "data" / "traffic_24h.csv")
    parser.add_argument("--start", type=int, default=50400,
                        help="sale-ramp start second from the project's forecaster")
    # Includes t=0 and t=90 so the full 90-second ramp endpoint is replayed.
    parser.add_argument("--duration", type=int, default=91)
    parser.add_argument("--scale", type=float, default=0.002,
                        help="0.002 maps the project's 25,000 RPS peak to 50 RPS")
    parser.add_argument("--url", default="http://localhost:5000/checkout")
    parser.add_argument("--prometheus-url", default="http://localhost:9090")
    parser.add_argument("--output", type=Path, default=project / "data" / "live_replay_results.csv")
    parser.add_argument("--requests-output", type=Path,
                        default=project / "data" / "live_replay_requests.csv")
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

    api_port_forward = ensure_port_forward("api", 5000, 5000,
                                           args.url.rsplit("/", 1)[0] + "/healthz")
    prom_port_forward = ensure_port_forward("prometheus", 9090, 9090,
                                            args.prometheus_url.rstrip("/") + "/-/healthy")

    by_second: dict[int, list[tuple[int, float]]] = {i: [] for i in range(args.duration)}
    all_results: list[tuple[int, int, float]] = []
    e2e_samples: list[tuple[float, float]] = []
    e2e_errors: list[str] = []
    stop_sampler = threading.Event()
    sampler = threading.Thread(target=metric_sampler,
                               args=(args.prometheus_url, stop_sampler, e2e_samples, e2e_errors),
                               daemon=True)
    wall_start = time.monotonic()
    future_map = {}
    try:
        sampler.start()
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
    finally:
        stop_sampler.set()
        if sampler.ident is not None:
            sampler.join(timeout=5)
        for proc in (api_port_forward, prom_port_forward):
            if proc is not None:
                proc.terminate()
                proc.wait(timeout=5)
    drained, remaining_queue = wait_for_queue_drain()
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

    args.requests_output.parent.mkdir(parents=True, exist_ok=True)
    with args.requests_output.open("w", newline="", encoding="utf-8") as dest:
        writer = csv.writer(dest)
        writer.writerow(["source_second", "status_code", "api_latency_ms", "accepted"])
        for offset, status, latency_ms in sorted(all_results):
            writer.writerow([args.start + offset, status, latency_ms, int(200 <= status < 300)])

    e2e_file = args.output.with_name(args.output.stem + "_e2e_p99.csv")
    with e2e_file.open("w", newline="", encoding="utf-8") as dest:
        writer = csv.writer(dest)
        writer.writerow(["unix_time", "end_to_end_p99_ms"])
        writer.writerows(e2e_samples)

    attempts = len(all_results)
    accepted = sum(200 <= status < 300 for _, status, _ in all_results)
    failures = attempts - accepted
    all_latency = [latency for _, status, latency in all_results if 200 <= status < 300]
    latency_stats = latency_summary(all_latency, resamples=2_000) if all_latency else {}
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
        "queue_drained": drained,
        "remaining_queue_messages": remaining_queue,
        "api_response_latency_ms": latency_stats,
        "results_csv": str(args.output),
        "request_results_csv": str(args.requests_output),
        "end_to_end_p99_max_ms": max((v for _, v in e2e_samples), default=None),
        "end_to_end_p99_samples": len(e2e_samples),
        "end_to_end_p99_csv": str(e2e_file),
        "prometheus_sample_errors": e2e_errors[:3],
        "note": "API response latency is enqueue latency; end-to-end p99 is sampled from Prometheus."
    }
    print(json.dumps(summary, indent=2))


if __name__ == "__main__":
    main()
