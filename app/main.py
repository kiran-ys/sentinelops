"""SentinelOps AI inference API with Prometheus metrics and drift detection."""
import os
import time
from collections import deque

from fastapi import FastAPI, HTTPException
from fastapi.responses import Response
from prometheus_client import CONTENT_TYPE_LATEST, Counter, Gauge, Histogram, generate_latest
from pydantic import BaseModel, Field

from app import model as m

app = FastAPI(title="SentinelOps Inference API", version="1.0.0")

REQUESTS = Counter("sentinel_requests_total", "Prediction requests", ["status"])
PREDICTIONS = Counter("sentinel_predictions_total", "Predictions by label", ["label"])
LATENCY = Histogram("sentinel_latency_seconds", "Prediction latency")
CONFIDENCE = Gauge("sentinel_model_confidence_avg", "Rolling avg confidence (last 100)")
DRIFT = Gauge("sentinel_model_drift", "1 if model drift detected, else 0")
INFO = Gauge("sentinel_model_info", "Model version info", ["version"])

DRIFT_THRESHOLD = float(os.environ.get("DRIFT_THRESHOLD", "0.60"))
_window = deque(maxlen=100)
_model = m.load()
INFO.labels(version=m.MODEL_VERSION).set(1)
CONFIDENCE.set(1.0)
_healthy = True


class PredictIn(BaseModel):
    text: str = Field(..., min_length=1, max_length=2000)


@app.get("/")
def root():
    return {"service": "sentinelops", "model_version": m.MODEL_VERSION}


@app.get("/healthz")
def healthz():
    if not _healthy:
        raise HTTPException(503, "unhealthy")
    return {"status": "ok"}


@app.get("/readyz")
def readyz():
    return {"ready": _model is not None}


@app.post("/predict")
def predict(body: PredictIn):
    start = time.perf_counter()
    try:
        probs = _model.predict_proba([body.text])[0]
        idx = probs.argmax()
        label, conf = _model.classes_[idx], float(probs[idx])
    except Exception:
        REQUESTS.labels("error").inc()
        raise HTTPException(500, "prediction failed") from None
    _window.append(conf)
    avg = sum(_window) / len(_window)
    CONFIDENCE.set(avg)
    DRIFT.set(1 if len(_window) >= 20 and avg < DRIFT_THRESHOLD else 0)
    PREDICTIONS.labels(label).inc()
    REQUESTS.labels("ok").inc()
    LATENCY.observe(time.perf_counter() - start)
    return {"label": label, "confidence": round(conf, 4), "model_version": m.MODEL_VERSION}


@app.post("/chaos/crash")
def chaos_crash():
    """Demo: make liveness probe fail so Kubernetes restarts the pod."""
    global _healthy
    _healthy = False
    return {"chaos": "liveness will now fail"}


@app.get("/metrics")
def metrics():
    return Response(generate_latest(), media_type=CONTENT_TYPE_LATEST)
