"""Pipeline step 1: check the raw tickets, mask them and split them."""
import argparse
import os

import pandas as pd
from sklearn.model_selection import GroupShuffleSplit

from masking import find_pii, mask

TEAMS = ["billing", "broadband", "device_support", "mobile_network", "sim_account"]


def prepare(raw):
    needed = {"ticket_id", "customer_name", "text", "team", "template_id"}
    missing = needed - set(raw.columns)
    if missing:
        raise ValueError("Missing columns: %s" % sorted(missing))
    if raw[list(needed)].isnull().any().any():
        raise ValueError("Empty values in the data")
    if set(raw["team"]) != set(TEAMS):
        raise ValueError("Unexpected teams: %s" % sorted(set(raw["team"])))

    data = raw.copy()
    data["text"] = [mask(t, n)[0] for t, n in zip(data["text"], data["customer_name"])]
    if any(find_pii(t) for t in data["text"]):
        raise ValueError("Personal data left after masking")
    data = data.drop(columns=["customer_name"])

    # Tickets written from the same template stay on the same side, so the test
    # set holds only wordings that the model has never seen. Splitting inside
    # each team keeps every team in both sets.
    train, test = [], []
    for _, rows in data.groupby("team"):
        split = GroupShuffleSplit(n_splits=1, test_size=0.25, random_state=42)
        a, b = next(split.split(rows, groups=rows["template_id"]))
        train.append(rows.iloc[a])
        test.append(rows.iloc[b])
    return pd.concat(train), pd.concat(test)


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("--input", default="/opt/ml/processing/input/data/tickets.csv")
    p.add_argument("--output", default="/opt/ml/processing/output")
    a = p.parse_args()
    train, test = prepare(pd.read_csv(a.input))
    for name, frame in (("train", train), ("test", test)):
        folder = os.path.join(a.output, name)
        os.makedirs(folder, exist_ok=True)
        frame.to_csv(os.path.join(folder, name + ".csv"), index=False)
        print(name, len(frame), "tickets")
