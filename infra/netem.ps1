docker exec autoscaler-worker3 bash -c "apt-get update && apt-get install -y iproute2 iputils-ping"
docker exec autoscaler-worker4 bash -c "apt-get update && apt-get install -y iproute2 iputils-ping"
docker exec autoscaler-worker bash -c "apt-get update && apt-get install -y iputils-ping"
docker exec autoscaler-worker3 tc qdisc add dev eth0 root netem delay 100ms 10ms
docker exec autoscaler-worker4 tc qdisc add dev eth0 root netem delay 100ms 10ms