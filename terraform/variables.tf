variable "kubeconfig" {
  type    = string
  default = "~/.kube/config"
}
variable "kube_context" {
  type    = string
  default = "kind-sentinelops"
}
variable "kps_version" {
  type    = string
  default = "67.9.0"
}
variable "argocd_version" {
  type    = string
  default = "7.7.11"
}
variable "metrics_server_version" {
  type    = string
  default = "3.12.2"
}
