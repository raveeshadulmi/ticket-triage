"""Pipeline step 3: score the model on unseen wordings and write the report."""
import argparse
import json
import os
import tarfile
import tempfile

import joblib
import pandas as pd
from sklearn.metrics import f1_score, recall_score


def evaluate(model, test):
    truth, predicted = test["team"], model.predict(test["text"])
    teams = sorted(truth.unique())
    recalls = recall_score(truth, predicted, labels=teams, average=None, zero_division=0)
    # The baseline sends every ticket to the busiest team.
    baseline = [truth.value_counts().idxmax()] * len(truth)
    f1 = f1_score(truth, predicted, average="macro", zero_division=0)
    base_f1 = f1_score(truth, baseline, average="macro", zero_division=0)
    return {
        "metrics": {
            "macro_f1": {"value": round(float(f1), 4)},
            "min_team_recall": {"value": round(float(recalls.min()), 4)},
            "lift_over_baseline": {"value": round(float(f1 - base_f1), 4)},
        },
        "recall_by_team": {t: round(float(r), 4) for t, r in zip(teams, recalls)},
        "test_tickets": len(test),
    }


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("--model", default="/opt/ml/processing/input/model/model.tar.gz")
    p.add_argument("--test", default="/opt/ml/processing/input/test/test.csv")
    p.add_argument("--output", default="/opt/ml/processing/output/evaluation")
    a = p.parse_args()
    with tempfile.TemporaryDirectory() as folder:
        with tarfile.open(a.model) as tar:  # our own artifact, made by the training step
            tar.extractall(folder)
        model = joblib.load(os.path.join(folder, "model.joblib"))
    report = evaluate(model, pd.read_csv(a.test))
    os.makedirs(a.output, exist_ok=True)
    with open(os.path.join(a.output, "evaluation.json"), "w") as f:
        json.dump(report, f, indent=2)
    print(json.dumps(report, indent=2))
