"""Run one repeatable 90-second replay under HPA or KEDA and record scaling."""

from __future__ import annotations

import argparse
import csv
import json
import subprocess
import sys
import time
from pathlib import Path
from urllib.request import urlopen


ROOT = Path(__file__).resolve().parents[1]


def run(command: list[str], check: bool = True) -> str:
    result = subprocess.run(command, cwd=ROOT, text=True, capture_output=True)
    if check and result.returncode:
        raise RuntimeError(f"Command failed: {' '.join(command)}\n{result.stderr or result.stdout}")
    return result.stdout.strip()


def apply_mode(mode: str) -> None:
    run(["kubectl", "delete", "scaledobject", "worker-queue-scaler", "--ignore-not-found=true"], check=False)
    run(["kubectl", "delete", "hpa", "worker-hpa", "--ignore-not-found=true"], check=False)
    run(["kubectl", "scale", "deployment/worker", "--replicas=2"])
    run(["kubectl", "rollout", "status", "deployment/worker", "--timeout=180s"])
    manifest = ROOT / "infra" / ("hpa.yaml" if mode == "hpa" else "keda.yaml")
    run(["kubectl", "apply", "-f", str(manifest)])
    if mode == "keda":
        run(["kubectl", "wait", "--for=condition=Ready", "scaledobject/worker-queue-scaler", "--timeout=120s"])


def snapshot(mode: str, elapsed: float) -> dict[str, object]:
    deployment = json.loads(run(["kubectl", "get", "deployment", "worker", "-o", "json"]))
    spec = deployment.get("spec", {})
    status = deployment.get("status", {})
    try:
        hpas = json.loads(run(["kubectl", "get", "hpa", "-o", "json"]))["items"]
        scaler = next((h for h in hpas if h["metadata"]["name"] == "worker-hpa" or
                       h["metadata"]["name"].startswith("keda-hpa-worker-queue-scaler")), None)
    except Exception:
        scaler = None
    try:
        queue_text = run(["kubectl", "exec", "deployment/rabbitmq", "--", "rabbitmqctl", "-q",
                          "list_queues", "name", "messages"])
        queued = next((int(line.split()[1]) for line in queue_text.splitlines()
                       if line.split() and line.split()[0] == "requests"), None)
    except Exception:
        queued = None
    return {"mode": mode, "elapsed_seconds": round(elapsed, 2),
            "desired_replicas": spec.get("replicas"), "ready_replicas": status.get("readyReplicas", 0),
            "queue_messages": queued,
            "hpa_name": scaler["metadata"]["name"] if scaler else None,
            "hpa_desired_replicas": scaler.get("status", {}).get("desiredReplicas") if scaler else None,
            "hpa_current_metrics": json.dumps(scaler.get("status", {}).get("currentMetrics", [])) if scaler else None}


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("mode", choices=("hpa", "keda"))
    parser.add_argument("--api-url", default="http://localhost:5000")
    parser.add_argument("--scale", type=float, default=0.002)
    args = parser.parse_args()

    # Fail early if the required API port-forward is not available.
    with urlopen(args.api_url.rstrip("/") + "/healthz", timeout=5) as response:
        if response.status != 200:
            raise SystemExit(f"API health check returned {response.status}")

    apply_mode(args.mode)
    result_file = ROOT / "data" / f"{args.mode}_replay_results.csv"
    request_file = ROOT / "data" / f"{args.mode}_replay_requests.csv"
    replay = [sys.executable, str(ROOT / "load" / "traffic_replay.py"),
              "--scale", str(args.scale), "--url", args.api_url.rstrip("/") + "/checkout",
              "--output", str(result_file), "--requests-output", str(request_file)]
    proc = subprocess.Popen(replay, cwd=ROOT, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True)
    started = time.monotonic()
    rows = []
    try:
        while proc.poll() is None:
            rows.append(snapshot(args.mode, time.monotonic() - started))
            time.sleep(1)
        output = proc.stdout.read() if proc.stdout else ""
        if proc.returncode:
            raise RuntimeError(output)
        print(output.strip())
    finally:
        if proc.poll() is None:
            proc.terminate()
            proc.wait(timeout=10)

    rows.append(snapshot(args.mode, time.monotonic() - started))
    trace_file = ROOT / "data" / f"{args.mode}_scaling_timeline.csv"
    with trace_file.open("w", newline="", encoding="utf-8") as dest:
        writer = csv.DictWriter(dest, fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)
    print(f"Autoscaler timeline saved to: {trace_file}")
    print(f"Replay requests saved to: {request_file}")


if __name__ == "__main__":
    main()
