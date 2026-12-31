"""Settings shared by the scripts: config.json plus the CloudFormation outputs."""
import json
import os
import pathlib

import boto3

ROOT = pathlib.Path(__file__).resolve().parent
CONFIG = json.loads((ROOT / "config.json").read_text())


def session():
    region = os.environ.get("AWS_REGION") or os.environ.get("AWS_DEFAULT_REGION")
    s = boto3.Session(region_name=region)
    if not s.region_name:
        raise SystemExit("Set AWS_REGION first, for example: export AWS_REGION=ap-south-1")
    return s


def stack_outputs(sess):
    stack = sess.client("cloudformation").describe_stacks(StackName=CONFIG["stack_name"])["Stacks"][0]
    return {o["OutputKey"]: o["OutputValue"] for o in stack["Outputs"]}


def sklearn_image(region):
    account = CONFIG["sklearn_accounts"].get(region)
    if not account:
        raise SystemExit("No scikit-learn image listed for %s in config.json" % region)
    return "%s.dkr.ecr.%s.amazonaws.com/sagemaker-scikit-learn:%s" % (account, region, CONFIG["sklearn_tag"])


def save_evidence(name, data):
    folder = ROOT / "build" / "evidence"
    folder.mkdir(parents=True, exist_ok=True)
    path = folder / name
    path.write_text(json.dumps(data, indent=2, default=str))
    print("Saved", path.relative_to(ROOT))
    return path
