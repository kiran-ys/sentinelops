# metrics-server: required for HPA CPU autoscaling
resource "helm_release" "metrics_server" {
  name       = "metrics-server"
  repository = "https://kubernetes-sigs.github.io/metrics-server/"
  chart      = "metrics-server"
  namespace  = "kube-system"
  version    = var.metrics_server_version
  set {
    name  = "args[0]"
    value = "--kubelet-insecure-tls" # local clusters (kind) use self-signed kubelet certs
  }
}

# Grafana auto-loads ConfigMaps labelled grafana_dashboard=1
resource "kubernetes_config_map" "dashboard" {
  metadata {
    name      = "sentinelops-dashboard"
    namespace = kubernetes_namespace.monitoring.metadata[0].name
    labels    = { grafana_dashboard = "1" }
  }
  data = {
    "sentinelops.json" = replace(file("${path.module}/../monitoring/grafana/provisioning/dashboards/sentinelops.json"), "\"uid\": \"prom\"", "\"uid\": \"prometheus\"")
  }
}

# Alert rules (same as monitoring/alerts.yml) as a PrometheusRule
resource "kubernetes_manifest" "alerts" {
  manifest = {
    apiVersion = "monitoring.coreos.com/v1"
    kind       = "PrometheusRule"
    metadata = {
      name      = "sentinelops-alerts"
      namespace = kubernetes_namespace.monitoring.metadata[0].name
      labels    = { release = "kps" }
    }
    spec = yamldecode(file("${path.module}/../monitoring/alerts.yml"))
  }
  depends_on = [helm_release.kube_prometheus]
}

# ArgoCD Application: GitOps sync of k8s/ from GitHub
resource "kubernetes_manifest" "argocd_app" {
  manifest   = yamldecode(file("${path.module}/../argocd/application.yaml"))
  depends_on = [helm_release.argocd]
}
