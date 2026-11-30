output "grafana" { value = "kubectl -n monitoring port-forward svc/kps-grafana 3000:80  (admin / prom-operator)" }
output "argocd" { value = "kubectl -n argocd port-forward svc/argocd-server 8080:443" }
