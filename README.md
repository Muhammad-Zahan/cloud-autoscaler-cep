# Cloud autoscaler project

## Run

From the project folder in PowerShell:

```powershell
make up
```

This creates the kind cluster only when it does not exist, loads the local images, applies the services and observability manifests, installs Metrics Server and KEDA, and sets the zone-b network delay. It does not delete an existing cluster. `make` must be installed for this command; alternatively run `powershell -ExecutionPolicy Bypass -File .\up.ps1`.

The cluster must have Docker, kind, kubectl, and network access for the first Metrics Server/KEDA installation. To see current state, run `kubectl get nodes -L topology.kubernetes.io/zone` and `kubectl get pods -A`.

## Replay and reports

With API and Prometheus reachable, run the existing scaled replay:

```powershell
python .\load\traffic_replay.py
```

It writes request results and a summary under `data/`. The API response latency measures enqueue time. End-to-end p99 is sampled from the worker histogram in Prometheus; these are separate measurements.

Rebuild the model outputs from the committed 24-hour trace:

```powershell
python -m algorithm.forecaster
python -m algorithm.predictive_controller
python -m algorithm.predictive_simulator
python -m algorithm.reactive_baseline
python -m algorithm.cost_model
python -m algorithm.forecast_slo_analysis
python -m algorithm.sizing_analysis
```

Run the tests with `python -m pytest -q`. The two Hypothesis property tests each request 10,000 generated cases.

## Evidence and limits

- The recorded 91-second replay attempted 2,321 requests and accepted all 2,321. Reported API enqueue latency was p50 73.93 ms, p99 97.37 ms, and p99.9 436.15 ms. API enqueue latency is not the end-to-end SLO.
- The Grafana screenshot during that replay showed end-to-end p99 reaching about 800 ms. The p99 < 300 ms SLO was not met in that observed run.
- The latest deterministic simulator run completed 53,127,882 requests in both scenarios. It used 2,039,320 predictive and 16,183,029 reactive worker-seconds, a simulated worker-time reduction of 87.4%. This is not an observed cloud-bill saving. A local kind cluster has no supplied USD worker-hour price, so the project does not claim measured USD per million requests.
- The forecast replay had 12,221.91 RPS mean absolute error and 92.74% mean absolute percentage error. With the stated 31 RPS per-worker input, its M/M/c analysis modelled p99 SLO violations in 90 of 90 ramp seconds. The 31 RPS value is a lower-bound estimate from the prior two-worker run that reached at least 62 RPS, not a saturation measurement. The 20 ms work duration implies 50 RPS theoretically per worker; measured capacity remains unproven.
- HPA and KEDA manifests and a six-fault, five-repeat campaign runner are provided. Each fault run uses the final 20 seconds of the high-load ramp; the separate HPA/KEDA comparison uses the full sale trace. All six faults now have five runs. `data/fault_campaign_summary.csv` reports run-level bootstrap 95% confidence intervals for failed-request percentage, API p50/p99/p99.9, and sampled end-to-end p99. The worker/API fault runs were captured before the RabbitMQ reconnect fix; the RabbitMQ, zone, delay, and packet-loss runs were captured after it.
- The latest trace demo printed trace ID `1f4c1fc007d910f65e2484d1b5fa3117`. I could not verify its service list in Jaeger because the cluster connection was unavailable afterward; count the three-service trace requirement as unverified until the trace view shows `load-generator`, `api`, and `worker` together.
- One HPA replay and one KEDA replay have since been recorded. Each attempted and accepted 2,321 requests with no API request failures. HPA desired replicas peaked at 4 and its sampled end-to-end p99 peaked at 992.5 ms; KEDA stayed at 2 desired replicas and its sampled p99 peaked at 99.95 ms. These were sequential single runs, not randomized repeats; the latency difference is not proof of a general KEDA advantage. CSV evidence is in `data/hpa_*` and `data/keda_*`.
- The test uses local kind, so direct cloud billing for this project is USD 0. Laptop electricity was not separately metered. The cost report gives worker-hours per million requests; a cloud USD price is not applicable to this local run.
