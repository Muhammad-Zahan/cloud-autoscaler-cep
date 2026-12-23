$ErrorActionPreference = "Stop"

foreach ($node in @("autoscaler-worker3", "autoscaler-worker4")) {
    docker exec $node bash -lc 'command -v tc >/dev/null 2>&1 || (apt-get update && apt-get install -y iproute2)'
    if ($LASTEXITCODE -ne 0) { throw "Could not install or find tc in $node" }
    docker exec $node tc qdisc replace dev eth0 root netem delay 50ms 10ms
    if ($LASTEXITCODE -ne 0) { throw "Could not set netem delay on $node" }
}

docker exec autoscaler-worker3 tc qdisc show dev eth0
docker exec autoscaler-worker4 tc qdisc show dev eth0
