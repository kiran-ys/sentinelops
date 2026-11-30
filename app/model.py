"""Sentiment model: TF-IDF + Logistic Regression, trained from data/train.csv."""
import csv
import os

import joblib
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.linear_model import LogisticRegression
from sklearn.pipeline import make_pipeline

BASE = os.path.dirname(__file__)
DATA = os.path.join(BASE, "data", "train.csv")
MODEL_PATH = os.environ.get("MODEL_PATH", os.path.join(BASE, "model.joblib"))
MODEL_VERSION = os.environ.get("MODEL_VERSION", "v1")


def load_data(path=DATA):
    with open(path, newline="") as f:
        rows = list(csv.DictReader(f))
    return [r["text"] for r in rows], [r["label"] for r in rows]


def train(path=DATA, out=MODEL_PATH):
    X, y = load_data(path)
    pipe = make_pipeline(TfidfVectorizer(ngram_range=(1, 2)), LogisticRegression(max_iter=1000))
    pipe.fit(X, y)
    joblib.dump(pipe, out)
    return pipe


def load():
    if not os.path.exists(MODEL_PATH):
        return train()
    return joblib.load(MODEL_PATH)


if __name__ == "__main__":
    train()
    print(f"Model trained -> {MODEL_PATH}")
