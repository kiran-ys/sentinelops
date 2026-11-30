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

## Kubernetes deployment (Docker Desktop Kubernetes or minikube)
```bash
# 1. Platform: namespaces, Prometheus+Grafana, ArgoCD
cd terraform && terraform init && terraform apply && cd ..
# 2. Images (local cluster)
docker build -t sentinelops-api:local . && docker build -t sentinelops-healer:local healer
# 3. App (directly, or via ArgoCD below)
kubectl apply -k k8s
kubectl -n sentinelops port-forward svc/sentinelops-api 8088:80
```
In k8s mode the healer queries `prometheus-operated.monitoring:9090` and really performs rollbacks/restarts.

### GitOps with ArgoCD
1. Repo: https://github.com/kiran-ys/sentinelops
2. `kubectl apply -f argocd/application.yaml`
3. Every push to `main` → CI builds/scans/pushes the image → commits the new tag to `k8s/` → ArgoCD deploys it.

## Live demo script (for viva)
1. **Self-healing pod:** `curl -X POST localhost:8088/chaos/crash` → liveness probe fails → Kubernetes restarts the pod (`kubectl -n sentinelops get pods -w`).
2. **Auto-scaling:** `python3 loadtest/load.py -n 20000` → `kubectl -n sentinelops get hpa -w` shows replicas grow.
3. **Model drift → rollback:** `python3 loadtest/load.py -n 300 --drift` → Grafana confidence drops → `ModelDrift` alert → healer rolls back.
4. **Security gate:** introduce a vulnerable base image → Trivy fails the pipeline, nothing deploys.
5. **GitOps self-heal:** `kubectl -n sentinelops scale deploy sentinelops-api --replicas=0` → ArgoCD restores it from Git.

## Metrics exposed
`sentinel_requests_total`, `sentinel_latency_seconds`, `sentinel_predictions_total`, `sentinel_model_confidence_avg`, `sentinel_model_drift`, `sentinel_model_info`

## Local development
```bash
python3 -m venv .venv && .venv/bin/pip install -r requirements-dev.txt
.venv/bin/ruff check . && .venv/bin/bandit -r app healer -ll && .venv/bin/pytest
```
