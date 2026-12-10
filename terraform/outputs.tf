output "grafana" { value = "kubectl -n monitoring port-forward svc/kps-grafana 3001:80  (user admin; password: terraform output -raw grafana_admin_password)" }
output "argocd" { value = "kubectl -n argocd port-forward svc/argocd-server 8080:443" }

output "grafana_admin_password" {
  value     = random_password.grafana_admin.result
  sensitive = true
}
