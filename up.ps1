$ErrorActionPreference = "Stop"

$clusters = kind get clusters
if ($LASTEXITCODE -ne 0) { throw "Could not query kind clusters" }
if ($clusters -notcontains "autoscaler") {
    kind create cluster --name autoscaler --config infra/kind.yaml
    if ($LASTEXITCODE -ne 0) { throw "Could not create the autoscaler cluster" }
}

kubectl cluster-info | Out-Null
if ($LASTEXITCODE -ne 0) { throw "kubectl is not connected to the autoscaler cluster" }

foreach ($image in @("rabbitmq:3-management", "worker:v4", "api:v2")) {
    docker image inspect $image | Out-Null
    if ($LASTEXITCODE -ne 0) { throw "Docker image is missing: $image" }
    $archive = Join-Path $env:TEMP (([guid]::NewGuid().ToString()) + ".tar")
    try {
        docker save --platform linux/amd64 $image -o $archive
        if ($LASTEXITCODE -ne 0) { throw "Could not save Docker image: $image" }
        kind load image-archive $archive --name autoscaler
        if ($LASTEXITCODE -ne 0) { throw "Could not load Docker image: $image" }
    }
    finally {
        Remove-Item -LiteralPath $archive -Force -ErrorAction SilentlyContinue
    }
}

kubectl apply -f infra/rabbitmq.yaml
if ($LASTEXITCODE -ne 0) { throw "Could not apply RabbitMQ manifest" }
kubectl apply -f infra/worker-deployment.yaml
if ($LASTEXITCODE -ne 0) { throw "Could not apply worker manifest" }
kubectl apply -f infra/api-deployment.yaml
if ($LASTEXITCODE -ne 0) { throw "Could not apply API manifest" }
kubectl apply -f infra/prometheus.yaml
if ($LASTEXITCODE -ne 0) { throw "Could not apply Prometheus manifest" }
kubectl apply -f infra/jaeger.yaml
if ($LASTEXITCODE -ne 0) { throw "Could not apply Jaeger manifest" }
kubectl apply -f infra/grafana.yaml
if ($LASTEXITCODE -ne 0) { throw "Could not apply Grafana manifest" }

& .\infra\setup-autoscalers.ps1
if ($LASTEXITCODE -ne 0) { throw "Metrics Server or KEDA setup failed" }

& .\infra\netem.ps1
if ($LASTEXITCODE -ne 0) { throw "Could not configure the zone-b network delay" }

kubectl rollout status deployment/rabbitmq --timeout=180s
if ($LASTEXITCODE -ne 0) { throw "RabbitMQ did not become ready" }
kubectl rollout status deployment/worker --timeout=240s
if ($LASTEXITCODE -ne 0) { throw "Worker did not become ready" }
kubectl rollout status deployment/api --timeout=180s
if ($LASTEXITCODE -ne 0) { throw "API did not become ready" }
kubectl rollout status deployment/prometheus --timeout=180s
if ($LASTEXITCODE -ne 0) { throw "Prometheus did not become ready" }
kubectl rollout status deployment/jaeger --timeout=180s
if ($LASTEXITCODE -ne 0) { throw "Jaeger did not become ready" }
kubectl rollout status deployment/grafana --timeout=180s
if ($LASTEXITCODE -ne 0) { throw "Grafana did not become ready" }
kubectl get pods -o wide
