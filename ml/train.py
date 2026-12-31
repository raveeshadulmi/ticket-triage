"""Pipeline step 2: train the ticket router (TF-IDF + logistic regression)."""
import argparse
import json
import os
import tarfile
import tempfile

import joblib
import numpy as np
import pandas as pd
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.linear_model import LogisticRegression
from sklearn.pipeline import Pipeline


def train(frame, label_noise=0.0):
    labels = frame["team"].to_numpy(dtype=object).copy()
    if label_noise > 0:
        # Used only to make a deliberately bad model for the gate test.
        rng = np.random.RandomState(0)
        pick = rng.rand(len(labels)) < label_noise
        labels[pick] = rng.choice(sorted(set(labels)), pick.sum())
    model = Pipeline([
        # No stop-word list: the scikit-learn one contains the word "bill".
        ("tfidf", TfidfVectorizer(ngram_range=(1, 2), sublinear_tf=True)),
        ("classifier", LogisticRegression(C=10, max_iter=1000, class_weight="balanced")),
    ])
    return model.fit(frame["text"], labels.astype(str))


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("--label-noise", type=float, default=0.0)
    p.add_argument("--run-id", default="local")
    p.add_argument("--train", default="/opt/ml/processing/input/train/train.csv")
    p.add_argument("--output", default="/opt/ml/processing/output/model")
    a = p.parse_args()

    frame = pd.read_csv(a.train)
    os.makedirs(a.output, exist_ok=True)
    with tempfile.TemporaryDirectory() as folder:
        joblib.dump(train(frame, a.label_noise), os.path.join(folder, "model.joblib"))
        # The pipeline run's id travels with the model, so the live endpoint
        # can later prove which run its model came from.
        with open(os.path.join(folder, "metadata.json"), "w") as f:
            json.dump({"run_id": a.run_id, "label_noise": a.label_noise}, f)
        # SageMaker expects one archive: the model plus its serving code.
        here = os.path.dirname(os.path.abspath(__file__))
        with tarfile.open(os.path.join(a.output, "model.tar.gz"), "w:gz") as tar:
            for name in ("model.joblib", "metadata.json"):
                tar.add(os.path.join(folder, name), arcname=name)
            tar.add(os.path.join(here, "inference.py"), arcname="code/inference.py")
    print("trained on", len(frame), "tickets, label noise", a.label_noise)
