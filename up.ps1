kind delete cluster --name autoscaler
kind create cluster --name autoscaler --config infra/kind.yaml
.\infra\netem.ps1
foreach($i in "rabbitmq:3-management","worker:v3","api:v1"){
docker save --platform linux/amd64 $i -o img.tar
kind load image-archive img.tar --name autoscaler
Remove-Item img.tar
}
kubectl apply -f infra/rabbitmq.yaml
kubectl apply -f infra/worker-deployment.yaml
kubectl apply -f infra/api-deployment.yaml
kubectl get pods -o wide -w
