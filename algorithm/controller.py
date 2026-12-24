"""Live controller using Prometheus input and kubectl as the actuator.

Run on the machine with kubectl configured. Defaults are explicit and can be
overridden for the metric names used by the deployment.
"""

from __future__ import annotations

import argparse
import base64
import json
import os
import subprocess
import time
from collections import deque
from urllib.parse import quote, urlencode
from urllib.request import Request, urlopen

from algorithm.optimizer import early_spike_fallback, optimize_workers


def query_prometheus(base_url: str, query: str, timeout: float = 5.0) -> float:
    url = f"{base_url.rstrip('/')}/api/v1/query?{urlencode({'query': query})}"
    with urlopen(url, timeout=timeout) as response:
        result = json.load(response)
    if result.get("status") != "success":
        raise RuntimeError(f"Prometheus query failed: {result}")
    values = result.get("data", {}).get("result", [])
    if not values:
        raise RuntimeError(f"Prometheus returned no series for: {query}")
    return float(values[0]["value"][1])


def scale_deployment(name: str, replicas: int, namespace: str = "default") -> None:
    subprocess.run(["kubectl", "-n", namespace, "scale", f"deployment/{name}",
                    f"--replicas={replicas}"], check=True)


def query_queue_depth(base_url: str, queue: str, username: str, password: str,
                      vhost: str = "/", timeout: float = 5.0) -> int:
    path = f"/api/queues/{quote(vhost, safe='')}/{quote(queue, safe='')}"
    token = base64.b64encode(f"{username}:{password}".encode()).decode()
    req = Request(base_url.rstrip("/") + path, headers={"Authorization": f"Basic {token}"})
    with urlopen(req, timeout=timeout) as response:
        value = json.load(response)
    return int(value.get("messages", value.get("messages_ready", 0)))


def run(args: argparse.Namespace) -> None:
    samples: deque[float] = deque(maxlen=args.history)
    last, last_up = args.min_replicas, 0.0
    while True:
        try:
            arrival = max(0.0, query_prometheus(args.prometheus, args.arrival_query))
            queue_depth = query_queue_depth(args.rabbit_management_url, args.queue,
                                            args.rabbit_user, args.rabbit_password, args.vhost)
            samples.append(arrival)

            # Conservative operational fallback: current observed arrival rate.
            # A historical seasonal forecast is used only when a full history
            # exists; the project forecaster needs two complete seasons.
            predicted = arrival
            if len(samples) >= args.history:
                from algorithm.forecaster import holt_winters_forecast
                predicted = float(holt_winters_forecast(list(samples), args.horizon)[-1])

            # An observed queue is an early-spike fallback: plan for new traffic
            # plus draining the current backlog before cold-started workers arrive.
            if queue_depth >= args.fallback_queue_threshold:
                decision = early_spike_fallback(
                    predicted, queue_depth, cold_start_seconds=args.cold_start_seconds,
                    min_workers=args.min_replicas, max_workers=args.max_replicas,
                    target_p99_seconds=args.target_p99_seconds,
                    service_rate=args.service_rate,
                )
            else:
                decision = optimize_workers(
                    predicted, min_workers=args.min_replicas, max_workers=args.max_replicas,
                    target_p99_seconds=args.target_p99_seconds,
                    service_rate=args.service_rate,
                )
            replicas = max(args.min_replicas, min(args.max_replicas, int(decision["workers"])))
            if replicas > last:
                last_up = time.time()
            elif time.time() - last_up < 120:
                replicas = last
            last = replicas
            scale_deployment(args.deployment, replicas, args.namespace)
            print(json.dumps({"ts": time.time(), "arrival_rps": arrival,
                              "queue_depth": queue_depth, "predicted_rps": predicted,
                              "replicas": replicas, "utilisation": decision["utilisation"]}), flush=True)
        except Exception as exc:
            # Do not scale down on telemetry failure; preserve current replicas.
            print(json.dumps({"ts": time.time(), "event": "controller_error",
                              "error": str(exc)}), flush=True)
        time.sleep(args.interval)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--prometheus", default=os.getenv("PROMETHEUS_URL", "http://localhost:9090"))
    parser.add_argument("--arrival-query", default=os.getenv("ARRIVAL_QUERY", "sum(rate(api_requests_accepted_total[1m]))"))
    parser.add_argument("--rabbit-management-url", default=os.getenv("RABBIT_MANAGEMENT_URL", "http://localhost:15672"))
    parser.add_argument("--rabbit-user", default=os.getenv("RABBIT_USER", "user"))
    parser.add_argument("--rabbit-password", default=os.getenv("RABBIT_PASSWORD", "changeme123"))
    parser.add_argument("--vhost", default="/")
    parser.add_argument("--queue", default="requests")
    parser.add_argument("--deployment", default="worker")
    parser.add_argument("--namespace", default="default")
    parser.add_argument("--interval", type=float, default=1.0)
    parser.add_argument("--history", type=int, default=7200)
    parser.add_argument("--horizon", type=int, default=45)
    parser.add_argument("--cold-start-seconds", type=float, default=45.0)
    parser.add_argument("--fallback-queue-threshold", type=int, default=8)
    parser.add_argument("--target-p99-seconds", type=float, default=0.3)
    parser.add_argument("--service-rate", type=float, default=31.0,
                        help="empirical lower-bound estimate: 62 requests/s across two workers in prior run")
    parser.add_argument("--min-replicas", type=int, default=2)
    parser.add_argument("--max-replicas", type=int, default=1000)
    args = parser.parse_args()
    if min(args.interval, args.cold_start_seconds, args.service_rate) <= 0 or args.history < 7200:
        parser.error("time/rate parameters must be positive and history at least 7200")
    run(args)


if __name__ == "__main__":
    main()
