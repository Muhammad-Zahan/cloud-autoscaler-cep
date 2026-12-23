$ErrorActionPreference = "Stop"

kubectl apply -f https://github.com/kubernetes-sigs/metrics-server/releases/download/v0.9.0/components.yaml
@'
{"spec":{"template":{"spec":{"containers":[{"name":"metrics-server","args":["--cert-dir=/tmp","--secure-port=10250","--kubelet-preferred-address-types=InternalIP,ExternalIP,Hostname","--kubelet-use-node-status-port","--metric-resolution=15s","--kubelet-insecure-tls"]}]}}}}
'@ | Set-Content -Encoding ascii metrics-server-patch.json
kubectl patch deployment metrics-server -n kube-system --type=strategic --patch-file metrics-server-patch.json
Remove-Item metrics-server-patch.json
kubectl rollout status deployment/metrics-server -n kube-system --timeout=180s

kubectl apply --server-side --force-conflicts -f https://github.com/kedacore/keda/releases/download/v2.21.2/keda-2.21.2.yaml
kubectl rollout status deployment/keda-operator -n keda --timeout=240s
kubectl rollout status deployment/keda-metrics-apiserver -n keda --timeout=240s
kubectl rollout status deployment/keda-admission -n keda --timeout=240s

kubectl top pods
kubectl get pods -n keda
