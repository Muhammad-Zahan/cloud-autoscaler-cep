"""Repeat six controlled faults during the same scaled sale-ramp replay."""

from __future__ import annotations

import argparse
import csv
import json
import math
import subprocess
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from algorithm.statistics import percentile, summarize_runs

FAULTS = ("worker-pod", "api-pod", "rabbitmq-pod", "zone-b", "network-delay", "packet-loss")


def run(command: list[str], check: bool = True) -> str:
    result = subprocess.run(command, cwd=ROOT, text=True, capture_output=True)
    if check and result.returncode:
        raise RuntimeError(f"{' '.join(command)} failed:\n{result.stderr or result.stdout}")
    return result.stdout.strip()


def prepare(mode: str) -> None:
    run(["kubectl", "delete", "scaledobject", "worker-queue-scaler",
         "--ignore-not-found=true", "--wait=true", "--timeout=120s"], check=False)
    run(["kubectl", "delete", "hpa", "worker-hpa",
         "--ignore-not-found=true", "--wait=true", "--timeout=120s"], check=False)
    run(["kubectl", "scale", "deployment/worker", "--replicas=2"])
    run(["kubectl", "rollout", "status", "deployment/worker", "--timeout=180s"])
    if mode != "none":
        run(["kubectl", "apply", "-f", str(ROOT / "infra" / ("hpa.yaml" if mode == "hpa" else "keda.yaml"))])
        if mode == "keda":
            run(["kubectl", "wait", "--for=condition=Ready", "scaledobject/worker-queue-scaler", "--timeout=120s"])


def pod_name(label: str) -> str:
    data = json.loads(run(["kubectl", "get", "pods", "-l", label, "-o", "json"]))
    pods = [p for p in data["items"] if p.get("status", {}).get("phase") == "Running"]
    if not pods:
        raise RuntimeError(f"no Running pods for {label}")
    return pods[0]["metadata"]["name"]


def inject(fault: str) -> tuple[dict[str, object], object]:
    """Apply a fault and return metadata plus an idempotent cleanup action."""
    if fault == "worker-pod":
        pod = pod_name("app=worker")
        run(["kubectl", "delete", "pod", pod, "--wait=false"])
        return {"target": pod}, lambda: None
    if fault == "api-pod":
        pod = pod_name("app=api")
        run(["kubectl", "delete", "pod", pod, "--wait=false"])
        return {"target": pod}, lambda: None
    if fault == "rabbitmq-pod":
        pod = pod_name("app=rabbitmq")
        run(["kubectl", "delete", "pod", pod, "--wait=false"])
        return {"target": pod}, lambda: None
    if fault == "zone-b":
        data = json.loads(run(["kubectl", "get", "nodes", "-l", "topology.kubernetes.io/zone=zone-b", "-o", "json"]))
        nodes = [n["metadata"]["name"] for n in data["items"]]
        if not nodes:
            raise RuntimeError("no zone-b nodes found")
        for node in nodes:
            run(["kubectl", "taint", "node", node, "fault=zone-b:NoExecute", "--overwrite"])
        def cleanup() -> None:
            for node in nodes:
                run(["kubectl", "taint", "node", node, "fault-"] , check=False)
        return {"target": ",".join(nodes)}, cleanup
    if fault == "network-delay":
        for node in ("autoscaler-worker3", "autoscaler-worker4"):
            run(["docker", "exec", node, "tc", "qdisc", "replace", "dev", "eth0", "root",
                 "netem", "delay", "100ms", "10ms"])
        def cleanup() -> None:
            for node in ("autoscaler-worker3", "autoscaler-worker4"):
                run(["docker", "exec", node, "tc", "qdisc", "replace", "dev", "eth0", "root",
                     "netem", "delay", "50ms", "10ms"], check=False)
        return {"target": "zone-b node containers; 100ms each egress"}, cleanup
    if fault == "packet-loss":
        for node in ("autoscaler-worker3", "autoscaler-worker4"):
            run(["docker", "exec", node, "tc", "qdisc", "replace", "dev", "eth0", "root",
                 "netem", "delay", "50ms", "10ms", "loss", "5%"])
        def cleanup() -> None:
            for node in ("autoscaler-worker3", "autoscaler-worker4"):
                run(["docker", "exec", node, "tc", "qdisc", "replace", "dev", "eth0", "root",
                     "netem", "delay", "50ms", "10ms"], check=False)
        return {"target": "zone-b node containers; 5% packet loss"}, cleanup
    raise ValueError(f"unknown fault: {fault}")


def one_run(fault: str, run_number: int, args: argparse.Namespace) -> dict[str, object]:
    prepare(args.scaler)
    result_csv = ROOT / "data" / f"fault_{fault}_{run_number}.csv"
    requests_csv = ROOT / "data" / f"fault_{fault}_{run_number}_requests.csv"
    replay = [sys.executable, str(ROOT / "load" / "traffic_replay.py"),
              "--start", str(args.start), "--duration", str(args.duration),
              "--scale", str(args.scale), "--output", str(result_csv),
              "--requests-output", str(requests_csv)]
    proc = subprocess.Popen(replay, cwd=ROOT, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True)
    cleanup = lambda: None
    details: dict[str, object] = {}
    try:
        time.sleep(args.fault_after_seconds)
        if proc.poll() is not None:
            raise RuntimeError("replay exited before fault injection")
        details, cleanup = inject(fault)
        if fault in ("network-delay", "packet-loss"):
            time.sleep(args.network_fault_seconds)
            cleanup()
            cleanup = lambda: None
        output, _ = proc.communicate(timeout=args.replay_timeout_seconds)
        if proc.returncode:
            raise RuntimeError(output)
        summary = json.loads(output)
        return {"fault": fault, "run": run_number, **details,
                "attempted": summary.get("attempted"), "accepted_2xx": summary.get("accepted_2xx"),
                "failed_percent": summary.get("failed_percent"),
                "api_p50_ms": summary.get("api_response_latency_ms", {}).get("p50"),
                "api_p99_ms": summary.get("api_response_latency_ms", {}).get("p99"),
                "api_p999_ms": summary.get("api_response_latency_ms", {}).get("p99.9"),
                "end_to_end_p99_max_ms": summary.get("end_to_end_p99_max_ms"),
                "e2e_samples": summary.get("end_to_end_p99_samples"),
                "queue_drained": summary.get("queue_drained"), "status": "completed"}
    except Exception as exc:
        if proc.poll() is None:
            proc.terminate()
            proc.wait(timeout=10)
        return {"fault": fault, "run": run_number, **details, "status": "error", "error": str(exc)}
    finally:
        cleanup()


def load_saved_run(fault: str, run_number: int) -> dict[str, object] | None:
    """Recover a finished replay from its raw files after an interrupted campaign."""
    result_csv = ROOT / "data" / f"fault_{fault}_{run_number}.csv"
    requests_csv = ROOT / "data" / f"fault_{fault}_{run_number}_requests.csv"
    e2e_csv = ROOT / "data" / f"fault_{fault}_{run_number}_e2e_p99.csv"
    if not all(path.is_file() for path in (result_csv, requests_csv, e2e_csv)):
        return None
    with result_csv.open(newline="", encoding="utf-8") as source:
        rows = list(csv.DictReader(source))
    with requests_csv.open(newline="", encoding="utf-8") as source:
        requests = list(csv.DictReader(source))
    with e2e_csv.open(newline="", encoding="utf-8") as source:
        e2e = list(csv.DictReader(source))
    accepted_latencies = [float(row["api_latency_ms"]) for row in requests
                          if row.get("accepted") == "1"]
    attempted = sum(int(row["attempted"]) for row in rows)
    accepted = sum(int(row["accepted_2xx"]) for row in rows)
    e2e_values = [float(row["end_to_end_p99_ms"]) for row in e2e
                  if row.get("end_to_end_p99_ms") not in (None, "")
                  and math.isfinite(float(row["end_to_end_p99_ms"]))]
    return {
        "fault": fault, "run": run_number,
        "attempted": attempted, "accepted_2xx": accepted,
        "failed_percent": 100 * (attempted - accepted) / attempted if attempted else None,
        "api_p50_ms": percentile(accepted_latencies, 50) if accepted_latencies else None,
        "api_p99_ms": percentile(accepted_latencies, 99) if accepted_latencies else None,
        "api_p999_ms": percentile(accepted_latencies, 99.9) if accepted_latencies else None,
        "end_to_end_p99_max_ms": max(e2e_values, default=None),
        "e2e_samples": len(e2e_values), "queue_drained": "not saved in prior run",
        "status": "completed_existing",
    }


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--scaler", choices=("none", "hpa", "keda"), required=True)
    parser.add_argument("--repeats", type=int, default=5)
    parser.add_argument("--fault-after-seconds", type=float, default=2.0)
    parser.add_argument("--network-fault-seconds", type=float, default=15.0)
    parser.add_argument("--replay-timeout-seconds", type=float, default=600.0)
    parser.add_argument("--scale", type=float, default=0.002)
    parser.add_argument("--start", type=int, default=50471,
                        help="start in the final high-load 20 seconds of the sale ramp")
    parser.add_argument("--duration", type=int, default=20,
                        help="high-load seconds per fault run; HPA/KEDA comparison uses full replay separately")
    parser.add_argument("--resume", action="store_true",
                        help="reuse completed run CSVs already present in data/")
    args = parser.parse_args()
    if args.repeats < 5:
        parser.error("the project requires at least five runs per fault")
    if (args.duration <= args.fault_after_seconds or args.fault_after_seconds < 0
            or args.start < 0 or args.scale <= 0 or args.network_fault_seconds <= 0):
        parser.error("duration must exceed fault injection time; start must be nonnegative; scale and fault durations positive")

    rows = []
    for fault in FAULTS:
        for run_number in range(1, args.repeats + 1):
            row = load_saved_run(fault, run_number) if args.resume else None
            if row is None:
                row = one_run(fault, run_number, args)
            rows.append(row)
            print(json.dumps(row), flush=True)
    raw_path = ROOT / "data" / "fault_campaign_raw.csv"
    fields = sorted({key for row in rows for key in row})
    with raw_path.open("w", newline="", encoding="utf-8") as dest:
        writer = csv.DictWriter(dest, fieldnames=fields)
        writer.writeheader()
        writer.writerows(rows)

    summary_rows = []
    for fault in FAULTS:
        group = [r for r in rows if r["fault"] == fault and
                 r.get("status") in ("completed", "completed_existing")]
        entry: dict[str, object] = {"fault": fault, "completed_runs": len(group), "required_runs": args.repeats}
        metrics = {
            "failed_percent": "failed_percent",
            "api_p50_ms": "api_p50_ms",
            "api_p99_ms": "api_p99_ms",
            "api_p999_ms": "api_p999_ms",
            "end_to_end_p99_max_ms": "e2e_p99_max_ms",
        }
        for source_name, output_name in metrics.items():
            values = [float(r[source_name]) for r in group
                      if r.get(source_name) is not None and
                      math.isfinite(float(r[source_name]))]
            if len(values) >= 2:
                ci = summarize_runs(values)
                entry[f"{output_name}_mean"] = ci["mean"]
                entry[f"{output_name}_ci95_low"] = ci["mean_ci95_low"]
                entry[f"{output_name}_ci95_high"] = ci["mean_ci95_high"]
        summary_rows.append(entry)
    summary_path = ROOT / "data" / "fault_campaign_summary.csv"
    summary_fields = sorted({key for row in summary_rows for key in row})
    with summary_path.open("w", newline="", encoding="utf-8") as dest:
        writer = csv.DictWriter(dest, fieldnames=summary_fields)
        writer.writeheader()
        writer.writerows(summary_rows)
    print(f"Raw results: {raw_path}")
    print(f"Summary with run-level bootstrap CIs: {summary_path}")


if __name__ == "__main__":
    main()
