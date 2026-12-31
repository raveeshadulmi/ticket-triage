"""Masking, data preparation, the model scripts, and the quality gate."""
import json
import os
import pathlib
import subprocess
import sys
import tarfile

import boto3
import pandas as pd
import pytest
from botocore.validate import ParamValidator

import inference
from masking import find_pii, mask
from pipeline.definition import build_definition, decide
from pipeline.local_gate_test import run
from prepare import prepare

ROOT = pathlib.Path(__file__).resolve().parents[1]


def test_mask_removes_every_personal_detail():
    text = ("Hi, I am Nimal Perera, NIC 000812644V or 200012345678, call +94 70 000 1234 or 0700001234, "
            "nimal.perera@example.com, card 4111 1111 1111 1111, ACC-004512, No. 25, Lotus Road. NIMAL")
    masked, _ = mask(text, "Nimal Perera")
    for secret in ("nimal", "perera", "000812644", "200012345678", "000 1234", "0700001234", "example.com",
                   "4111", "004512", "Lotus"):
        assert secret not in masked.lower() and secret not in masked
    assert not find_pii(masked)


def test_mask_keeps_the_complaint():
    text = "The 100 Mbps fibre line gives 5 Mbps and 4G is slow"
    assert mask(text, "Nimal Perera") == (text, {})


def test_test_set_has_only_unseen_wordings_and_no_names():
    train, test = prepare(pd.read_csv(ROOT / "data" / "tickets.csv"))
    assert not set(train["template_id"]) & set(test["template_id"])
    assert "customer_name" not in train and set(test["team"]) == set(train["team"])


def test_bad_data_is_refused():
    with pytest.raises(ValueError):
        prepare(pd.DataFrame({"text": ["x"]}))


def test_gate_registers_good_and_rejects_bad_model():
    assert run(0.0)[1] == ["RegisterModel"]
    _, steps, failed = run(0.9)
    assert steps == ["RejectModel"] and failed


@pytest.mark.parametrize("metric", ["macro_f1", "min_team_recall", "lift_over_baseline"])
def test_one_failed_metric_is_enough(metric):
    report = {"metrics": {m: {"value": 1.0} for m in ("macro_f1", "min_team_recall", "lift_over_baseline")}}
    assert decide(build_definition({}, "g"), report)[0] == ["RegisterModel"]
    report["metrics"][metric]["value"] = 0.1
    assert decide(build_definition({}, "g"), report) == (["RejectModel"], [metric])


def plain(value, key=""):
    """Replace pipeline variables with sample text so AWS's own schema can check the step."""
    if isinstance(value, dict):
        if set(value) & {"Get", "Std:Join"}:
            return "ml.t3.medium" if key == "InstanceType" else (
                "arn:aws:iam::123456789012:role/example" if key == "RoleArn" else "s3://bucket/key")
        return {k: plain(v, k) for k, v in value.items()}
    return [plain(v) for v in value] if isinstance(value, list) else value


def test_pipeline_steps_match_the_sagemaker_api():
    model = boto3.client("sagemaker", region_name="ap-south-1").meta.service_model
    steps = build_definition({}, "group")["Steps"]
    steps += steps[-1]["Arguments"]["IfSteps"]
    operations = {"Processing": "CreateProcessingJob", "RegisterModel": "CreateModelPackage"}
    checked = 0
    for step in steps:
        if step["Type"] in operations:
            arguments = plain(step["Arguments"])
            if step["Type"] == "Processing":  # the pipeline fills in the job name
                arguments["ProcessingJobName"] = "example"
            problems = ParamValidator().validate(
                arguments, model.operation_model(operations[step["Type"]]).input_shape)
            assert not problems.has_errors(), step["Name"] + ": " + problems.generate_report()
            checked += 1
    assert checked == 4


def test_scripts_run_in_order_as_they_do_in_the_containers(tmp_path):
    """Runs prepare, train and evaluate as programs, then serves the model."""
    ml, model_dir = ROOT / "ml", tmp_path / "model"
    model_dir.mkdir()

    def script(name, *args):
        subprocess.run([sys.executable, str(ml / name), *map(str, args)], check=True, cwd=str(tmp_path))

    script("prepare.py", "--input", ROOT / "data" / "tickets.csv", "--output", tmp_path)
    script("train.py", "--train", tmp_path / "train" / "train.csv", "--output", tmp_path,
           "--run-id", "run123", "--label-noise", "0")
    with tarfile.open(str(tmp_path / "model.tar.gz")) as tar:
        tar.extractall(str(model_dir))
    script("evaluate.py", "--model", tmp_path / "model.tar.gz", "--test", tmp_path / "test" / "test.csv",
           "--output", tmp_path)
    report = json.loads((tmp_path / "evaluation.json").read_text())
    assert decide(build_definition({}, "g"), report)[0] == ["RegisterModel"]
    assert os.path.exists(str(model_dir / "code" / "inference.py"))

    bundle = inference.model_fn(str(model_dir))
    text = inference.input_fn(json.dumps({"text": "I lost my SIM card and need a new SIM"}), "application/json")
    reply = json.loads(inference.output_fn(inference.predict_fn(text, bundle), "application/json")[0])
    assert reply["team"] == "sim_account" and reply["run_id"] == "run123"
    with pytest.raises(ValueError):
        inference.input_fn('{"text": ""}', "application/json")
