"""Local failure test: train a good and a deliberately bad model on this
machine and show what the pipeline's own quality gate does with each."""
import json
import pathlib
import sys

import pandas as pd

ROOT = pathlib.Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT), str(ROOT / "ml")]
from evaluate import evaluate  # noqa: E402
from pipeline.definition import GATE, build_definition, decide  # noqa: E402
from prepare import prepare  # noqa: E402
from train import train  # noqa: E402


def run(label_noise):
    train_set, test_set = prepare(pd.read_csv(ROOT / "data" / "tickets.csv"))
    report = evaluate(train(train_set, label_noise), test_set)
    steps, failed = decide(build_definition({}, "local"), report)
    return report, steps, failed


if __name__ == "__main__":
    print("Quality gate:", json.dumps(GATE))
    for name, noise, expected in (("GOOD MODEL", 0.0, ["RegisterModel"]),
                                  ("BAD MODEL (90% of training labels scrambled)", 0.9, ["RejectModel"])):
        report, steps, failed = run(noise)
        print("\n" + name)
        for metric, limit in GATE.items():
            value = report["metrics"][metric]["value"]
            print("  %-20s %.3f  needs %.2f  %s" % (metric, value, limit, "ok" if value >= limit else "FAIL"))
        print("  next pipeline step:", steps[0])
        if steps != expected:
            sys.exit("Unexpected gate decision")
    print("\nThe gate registers the good model and rejects the bad one.")
