# SentinelOps — Self-Healing AI Platform on Kubernetes

An end-to-end **MLOps + DevOps** platform that builds, secures, deploys, monitors and **automatically heals** an AI model service.

## Architecture

```
 Developer ──git push──► GitHub Actions CI/CD
                          │ 1. Lint (ruff)  2. SAST (bandit)  3. Unit tests (pytest)
                          │ 4. Docker build  5. Trivy image scan  6. Push to GHCR
                          │ 7. Bump image tag in k8s/ (GitOps commit)
                          ▼
                     Git repo (k8s/) ◄──── watches ──── ArgoCD (auto-sync, selfHeal)
                                                          │
                                                          ▼
 ┌───────────────────────── Kubernetes cluster ─────────────────────────┐
 │  sentinelops-api (FastAPI + ML model)  ◄── HPA (2–10 pods on CPU)     │
 │     │ /metrics                     liveness/readiness probes          │
 │     ▼                                                                 │
 │  Prometheus ──alerts──► (ApiDown, HighErrorRate, HighLatency, Drift)  │
 │     │            └────► Grafana dashboard                             │
 │     ▼                                                                 │
 │  Healer ──► Drift? roll back to previous revision                     │
 │         └─► Errors/down? rolling restart                              │
 └───────────────────────────────────────────────────────────────────────┘
        Platform (namespaces, Prometheus stack, ArgoCD) provisioned by Terraform
```

## Screenshots
| Grafana: live metrics & model confidence | ArgoCD: GitOps synced & healthy |
|---|---|
| ![Grafana](docs/screenshots/01-grafana-dashboard.png) | ![ArgoCD](docs/screenshots/02-argocd-app.png) |
| **CI/CD runs (GitHub Actions)** | **Security gate: Trivy blocks a vulnerable image** |
| ![Actions](docs/screenshots/05-github-actions.png) | ![Security gate](docs/screenshots/06-security-gate-run.png) |

API docs: [docs/screenshots/03-api-docs.png](docs/screenshots/03-api-docs.png)

## Tech stack
| Area | Tools |
|---|---|
| AI model | scikit-learn (TF-IDF + Logistic Regression sentiment classifier) |
| API | FastAPI, Uvicorn |
| Containers | Docker (multi-stage, non-root), Docker Compose |
| Orchestration | Kubernetes, HPA, probes, RBAC |
| CI/CD | GitHub Actions |
| DevSecOps | Ruff, Bandit (SAST), Trivy (image CVE scan) |
| GitOps | ArgoCD |
| IaC | Terraform (+ Helm provider) |
| Observability | Prometheus, Alertmanager rules, Grafana |
| Self-healing | Custom Python healer (Kubernetes API) |

## Project structure
```
app/            FastAPI service, model training, training data
tests/          Unit tests
healer/         Self-healing controller
k8s/            Deployment, Service, HPA, healer RBAC (kustomize)
terraform/      Namespaces + kube-prometheus-stack + ArgoCD
argocd/         ArgoCD Application (GitOps)
monitoring/     Prometheus config, alert rules, Grafana dashboard
loadtest/       Load + drift traffic generator
.github/        CI/CD pipeline
```

## Quick start (Docker Compose — easiest demo)
```bash
docker compose up -d --build
```
| Service | URL |
|---|---|
| API docs | http://localhost:8088/docs |
| Prometheus | http://localhost:9090 (Alerts tab) |
| Grafana | http://localhost:3000 → Dashboards → SentinelOps |

Try it:
```bash
curl -X POST localhost:8088/predict -H 'Content-Type: application/json' -d '{"text":"this app is amazing"}'
python3 loadtest/load.py -n 300            # normal traffic (confidence ~0.89)
python3 loadtest/load.py -n 300 --drift    # drifted traffic (confidence ~0.52) -> ModelDrift alert + healer
docker compose logs -f healer
```
Port 8000 busy? It's already mapped to 8088; change with `API_PORT=9000 docker compose up -d`.

## Kubernetes deployment (full GitOps setup)
Requires Docker, kubectl, Terraform and [kind](https://kind.sigs.k8s.io/) (`brew install kind`).
```bash
# 1. Local Kubernetes cluster
kind create cluster --name sentinelops
# 2. Platform: namespaces, Prometheus+Grafana, ArgoCD, metrics-server, dashboard, alerts, ArgoCD app
cd terraform && terraform init && terraform apply && cd ..
# 3. Nothing else! ArgoCD pulls k8s/ from GitHub and deploys the app + healer.
kubectl -n argocd get applications      # -> sentinelops  Synced  Healthy
```
Images are built for **amd64 + arm64** by CI and pulled from `ghcr.io/kiran-ys/`.

Open the UIs:
```bash
kubectl -n sentinelops port-forward svc/sentinelops-api 8090:80              # API  http://localhost:8090/docs
kubectl -n monitoring port-forward svc/kps-grafana 3001:80                   # Grafana  admin / prom-operator
kubectl -n argocd port-forward svc/argocd-server 8443:443                    # ArgoCD  https://localhost:8443
kubectl -n argocd get secret argocd-initial-admin-secret -o jsonpath='{.data.password}' | base64 -d   # ArgoCD admin password
```

### How the pieces cooperate
- **HPA owns replica count** — `replicas` is not in Git and ArgoCD ignores `/spec/replicas`, otherwise ArgoCD would undo every scale-up.
- **Healer restart** adds a `restartedAt` annotation that ArgoCD is told to ignore.
- **Healer rollback (drift)** first *pauses ArgoCD auto-sync* (break-glass), then rolls back to the previous revision, so GitOps doesn't re-deploy the bad model. A human fixes Git, then re-enables sync (`terraform apply`).

### Go live on the public internet
```bash
./scripts/go-live.sh
```
Starts the cluster if needed and opens free Cloudflare quick tunnels (no account) to the API, Grafana and ArgoCD.
Prints public `https://….trycloudflare.com` links. They work while the script runs and change each run.
Visitors get read-only Grafana/ArgoCD. Grafana admin password: `cd terraform && terraform output -raw grafana_admin_password`.

### If your Mac slept
The kind cluster's credentials can go stale (HPA shows `Unauthorized`). Fix: `docker restart sentinelops-control-plane`.

## Live demo script (for viva)
1. **Self-healing pod:** `curl -X POST localhost:8090/chaos/crash` → liveness probe fails → Kubernetes restarts the pod (`kubectl -n sentinelops get pods -w`).
2. **Auto-scaling:** `python3 loadtest/load.py --url http://localhost:8090 -n 20000` (or run it in-cluster, see docs/evidence) → `kubectl -n sentinelops get hpa -w` shows replicas grow.
3. **Model drift → rollback:** `python3 loadtest/load.py --url http://localhost:8090 -n 3000 --drift` → Grafana confidence drops → `ModelDrift` alert → healer rolls back.
4. **Security gate:** introduce a vulnerable base image → Trivy fails the pipeline, nothing deploys.
5. **GitOps self-heal:** `kubectl -n sentinelops delete svc sentinelops-api` → ArgoCD recreates it from Git within seconds.

Verified results of all 5 demos (pod crash, autoscaling, drift rollback, GitOps self-heal, security gate): [docs/evidence/demo-log.txt](docs/evidence/demo-log.txt)

## Metrics exposed
`sentinel_requests_total`, `sentinel_latency_seconds`, `sentinel_predictions_total`, `sentinel_model_confidence_avg`, `sentinel_model_drift`, `sentinel_model_info`

## Local development
```bash
python3 -m venv .venv && .venv/bin/pip install -r requirements-dev.txt
.venv/bin/ruff check . && .venv/bin/bandit -r app healer -ll && .venv/bin/pytest
```
