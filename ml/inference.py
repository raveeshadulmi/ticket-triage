"""Serving code that runs inside the SageMaker endpoint."""
import json
import os

import joblib


def model_fn(model_dir):
    with open(os.path.join(model_dir, "metadata.json")) as f:
        metadata = json.load(f)
    return {"model": joblib.load(os.path.join(model_dir, "model.joblib")), "metadata": metadata}


def input_fn(body, content_type):
    if content_type != "application/json":
        raise ValueError("Send application/json")
    text = json.loads(body).get("text")
    if not isinstance(text, str) or not text.strip() or len(text) > 5000:
        raise ValueError("'text' must be 1 to 5000 characters")
    return text


def predict_fn(text, bundle):
    model = bundle["model"]
    scores = dict(zip(model.classes_, (round(float(p), 4) for p in model.predict_proba([text])[0])))
    team = max(scores, key=scores.get)
    return {"team": str(team), "confidence": scores[team], "scores": scores,
            "run_id": bundle["metadata"]["run_id"]}


def output_fn(prediction, accept):
    return json.dumps(prediction), "application/json"
