#!/usr/bin/env bash
# Expose the local SentinelOps cluster on the public internet via Cloudflare quick tunnels.
# No account needed. URLs are random and change each run. Stop with Ctrl+C.
set -euo pipefail
cd "$(dirname "$0")/.."
LOG_DIR="${TMPDIR:-/tmp}/sentinelops-live"
mkdir -p "$LOG_DIR"

echo "Checking cluster..."
docker start sentinelops-control-plane >/dev/null 2>&1 || true
until kubectl -n argocd get applications.argoproj.io sentinelops \
      -o jsonpath='{.status.sync.status}{.status.health.status}' 2>/dev/null | grep -q SyncedHealthy; do
  echo "  waiting for app to be Synced/Healthy..."; sleep 5
done

cleanup() { echo; echo "Stopping tunnels..."; kill $(jobs -p) 2>/dev/null || true; }
trap cleanup EXIT INT TERM

pf() { # namespace service localport remoteport  (auto-restarts if it drops)
  while true; do kubectl -n "$1" port-forward "svc/$2" "$3:$4" >/dev/null 2>&1; sleep 1; done &
}
pf sentinelops sentinelops-api 8090 80
pf monitoring  kps-grafana     3001 80
pf argocd      argocd-server   8443 443
sleep 3

tunnel() { # name local-url [extra args]
  local name=$1 url=$2; shift 2
  cloudflared tunnel --no-autoupdate --url "$url" "$@" >"$LOG_DIR/$name.log" 2>&1 &
}
tunnel api     http://localhost:8090
tunnel grafana http://localhost:3001
tunnel argocd  https://localhost:8443 --no-tls-verify

url_of() { until grep -oE 'https://[a-z0-9-]+\.trycloudflare\.com' "$LOG_DIR/$1.log" 2>/dev/null | head -1; do sleep 1; done; }
API=$(url_of api); GRAFANA=$(url_of grafana); ARGO=$(url_of argocd)

cat <<EOF | tee "$LOG_DIR/urls.txt"

================  SentinelOps is LIVE  ================
 AI API (try it)   : $API/docs
 Predict example   : curl -X POST $API/predict -H 'Content-Type: application/json' -d '{"text":"great app"}'
 Grafana dashboard : $GRAFANA/d/sentinelops/sentinelops-overview
 ArgoCD (GitOps)   : $ARGO/applications/argocd/sentinelops
=======================================================
 Viewers get read-only access. Keep this running; Ctrl+C to stop.
EOF
wait
