"""SentinelOps self-healer: watches Prometheus and auto-remediates.

Rules:
  * ModelDrift  -> roll back Deployment to previous revision (bad model shipped)
  * HighErrorRate / API down -> rolling restart of the Deployment
A cooldown prevents flapping.
"""
import datetime as dt
import json
import logging
import os
import time
import urllib.parse
import urllib.request

PROM = os.environ.get("PROMETHEUS_URL", "http://localhost:9090")
MODE = os.environ.get("MODE", "k8s")  # k8s | compose (dry-run)
NS = os.environ.get("NAMESPACE", "sentinelops")
DEPLOY = os.environ.get("DEPLOYMENT", "sentinelops-api")
ARGO_APP = os.environ.get("ARGO_APP", "sentinelops")
ARGO_NS = os.environ.get("ARGO_NS", "argocd")
INTERVAL = int(os.environ.get("INTERVAL", "15"))
COOLDOWN = int(os.environ.get("COOLDOWN", "120"))

logging.basicConfig(level=logging.INFO, format="%(asctime)s healer %(levelname)s %(message)s")
log = logging.getLogger()

QUERIES = {
    "drift": "max(sentinel_model_drift)",
    "error_rate": 'sum(rate(sentinel_requests_total{status="error"}[1m]))'
    ' / clamp_min(sum(rate(sentinel_requests_total[1m])),0.001)',
    # number of healthy API pods; 0 means the whole service is down
    "up": 'sum(up{job="sentinelops-api"})',
}


def prom(q):
    if not PROM.startswith(("http://", "https://")):
        raise ValueError("PROMETHEUS_URL must be http(s)")
    url = f"{PROM}/api/v1/query?" + urllib.parse.urlencode({"query": q})
    with urllib.request.urlopen(url, timeout=5) as r:  # nosec B310
        res = json.load(r)["data"]["result"]
    return float(res[0]["value"][1]) if res else None


class K8s:
    def __init__(self):
        from kubernetes import client, config
        config.load_incluster_config()
        self.apps = client.AppsV1Api()
        self.custom = client.CustomObjectsApi()

    def pause_gitops(self):
        """Break-glass: stop ArgoCD auto-sync so it does not undo the rollback."""
        try:
            self.custom.patch_namespaced_custom_object(
                "argoproj.io", "v1alpha1", ARGO_NS, "applications", ARGO_APP,
                {"spec": {"syncPolicy": {"automated": None}}})
            log.warning("paused ArgoCD auto-sync for %s - fix Git, then re-enable", ARGO_APP)
        except Exception as e:  # ArgoCD may not be installed
            log.info("ArgoCD not paused: %s", e)

    def restart(self):
        now = dt.datetime.now(dt.UTC).isoformat()
        body = {"spec": {"template": {"metadata": {"annotations": {"sentinelops/restartedAt": now}}}}}
        self.apps.patch_namespaced_deployment(DEPLOY, NS, body)

    def rollback(self):
        dep = self.apps.read_namespaced_deployment(DEPLOY, NS)
        sel = ",".join(f"{k}={v}" for k, v in dep.spec.selector.match_labels.items())
        rss = self.apps.list_namespaced_replica_set(NS, label_selector=sel).items

        def rev(rs):
            return int(rs.metadata.annotations.get("deployment.kubernetes.io/revision", 0))
        rss.sort(key=rev, reverse=True)
        if len(rss) < 2:
            log.warning("no previous revision to roll back to")
            return
        self.pause_gitops()
        tpl = rss[1].spec.template
        tpl.metadata.labels.pop("pod-template-hash", None)
        self.apps.patch_namespaced_deployment(DEPLOY, NS, {"spec": {"template": tpl}})
        log.info("rolled back to revision %s", rev(rss[1]))


class DryRun:
    def restart(self):
        log.info("[dry-run] would restart deployment %s", DEPLOY)

    def rollback(self):
        log.info("[dry-run] would roll back deployment %s", DEPLOY)


def main():
    actor = K8s() if MODE == "k8s" else DryRun()
    last_action = 0.0
    log.info("watching %s every %ss (mode=%s)", PROM, INTERVAL, MODE)
    while True:
        try:
            m = {k: prom(q) for k, q in QUERIES.items()}
            log.info("metrics %s", m)
            if time.time() - last_action > COOLDOWN:
                if m["drift"] == 1:
                    log.warning("MODEL DRIFT detected -> rollback")
                    actor.rollback()
                    last_action = time.time()
                elif (m["error_rate"] or 0) > 0.05 or m["up"] == 0:
                    log.warning("errors/down detected -> restart")
                    actor.restart()
                    last_action = time.time()
        except Exception as e:  # keep healer alive no matter what
            log.error("cycle failed: %s", e)
        time.sleep(INTERVAL)


if __name__ == "__main__":
    main()
