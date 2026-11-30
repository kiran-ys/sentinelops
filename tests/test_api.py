from fastapi.testclient import TestClient

from app.main import app

client = TestClient(app)


def test_health():
    assert client.get("/healthz").status_code == 200


def test_predict_positive():
    r = client.post("/predict", json={"text": "I love this, it is great"})
    assert r.status_code == 200
    assert r.json()["label"] == "positive"


def test_predict_negative():
    r = client.post("/predict", json={"text": "terrible and broken, I hate it"})
    assert r.json()["label"] == "negative"


def test_validation():
    assert client.post("/predict", json={"text": ""}).status_code == 422


def test_metrics_exposed():
    client.post("/predict", json={"text": "great"})
    assert "sentinel_requests_total" in client.get("/metrics").text
