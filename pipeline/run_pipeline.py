"""Upload the code and data, create or update the pipeline, run it and wait.

  python pipeline/run_pipeline.py                 normal run
  python pipeline/run_pipeline.py --bad-model     run that the gate must stop
"""
import argparse
import hashlib
import json
import pathlib
import sys
import time

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1]))
from common import CONFIG, ROOT, save_evidence, session, sklearn_image, stack_outputs  # noqa: E402
from pipeline.definition import build_definition  # noqa: E402


def upload(s3, bucket):
    """Store the code under its own hash, so every run can be traced to its code."""
    files = sorted(p for p in (ROOT / "ml").iterdir() if p.suffix in (".py", ".json"))
    digest = hashlib.sha256(b"".join(p.name.encode() + p.read_bytes() for p in files)).hexdigest()[:12]
    for p in files:
        s3.upload_file(str(p), bucket, "code/%s/%s" % (digest, p.name))
    data = ROOT / "data" / "tickets.csv"
    data_key = "data/%s" % hashlib.sha256(data.read_bytes()).hexdigest()[:12]
    s3.upload_file(str(data), bucket, data_key + "/tickets.csv")
    base = "s3://%s/" % bucket
    return {"CodeUri": base + "code/" + digest, "DataUri": base + data_key}


def main():
    p = argparse.ArgumentParser()
    p.add_argument("--bad-model", action="store_true", help="scramble most training labels")
    a = p.parse_args()

    sess = session()
    outputs = stack_outputs(sess)
    sm = sess.client("sagemaker")
    values = upload(sess.client("s3"), outputs["Bucket"])
    values.update(RunsUri="s3://%s/runs" % outputs["Bucket"], RoleArn=outputs["SageMakerRoleArn"],
                  ImageUri=sklearn_image(sess.region_name),
                  InstanceType=CONFIG["pipeline_instance"])
    definition = build_definition(values, CONFIG["model_package_group"])
    request = dict(PipelineName=CONFIG["pipeline_name"], PipelineDefinition=json.dumps(definition),
                   RoleArn=outputs["SageMakerRoleArn"])
    try:
        sm.describe_pipeline(PipelineName=CONFIG["pipeline_name"])
        sm.update_pipeline(**request)
    except sm.exceptions.ResourceNotFound:
        sm.create_pipeline(**request)

    arn = sm.start_pipeline_execution(
        PipelineName=CONFIG["pipeline_name"],
        PipelineExecutionDisplayName="bad-model-test" if a.bad_model else "normal",
        PipelineParameters=[{"Name": "LabelNoise", "Value": "0.9" if a.bad_model else "0"}],
    )["PipelineExecutionArn"]
    print("Started", arn, "\nThis usually takes 10 to 15 minutes.")

    printed = {}
    while True:
        status = sm.describe_pipeline_execution(PipelineExecutionArn=arn)["PipelineExecutionStatus"]
        steps = sm.list_pipeline_execution_steps(
            PipelineExecutionArn=arn, SortOrder="Ascending")["PipelineExecutionSteps"]
        for s in steps:
            if printed.get(s["StepName"]) != s["StepStatus"]:
                printed[s["StepName"]] = s["StepStatus"]
                print("%-14s %-10s %s" % (s["StepName"], s["StepStatus"], s.get("FailureReason", "")), flush=True)
        if status in ("Succeeded", "Failed", "Stopped"):
            break
        time.sleep(20)

    print("Pipeline", status)
    kind = "bad-model" if a.bad_model else "normal"
    save_evidence("pipeline-%s.json" % kind, {"execution": arn, "status": status, "steps": steps})
    gate_blocked = printed.get("RejectModel") == "Failed" and "RegisterModel" not in printed
    if a.bad_model:
        print("The gate blocked the bad model, as intended." if gate_blocked else "UNEXPECTED: the gate did not block it.")
        sys.exit(0 if gate_blocked else 1)
    sys.exit(0 if status == "Succeeded" else 1)


if __name__ == "__main__":
    main()
