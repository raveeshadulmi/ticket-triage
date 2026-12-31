"""The SageMaker pipeline, as code.

PrepareData -> TrainModel -> EvaluateModel -> QualityGate
                                              |- pass: RegisterModel (waits for approval)
                                              |- fail: RejectModel   (nothing is registered)
"""
import json
import pathlib

GATE = json.loads((pathlib.Path(__file__).parents[1] / "ml" / "gate.json").read_text())


def param(name):
    return {"Get": "Parameters." + name}


def join(*parts):
    return {"Std:Join": {"On": "/", "Values": list(parts)}}


def processing_step(name, script, inputs, outputs, extra=None, arguments=None):
    code = {"InputName": "code", "S3Input": s3_input(param("CodeUri"), "/opt/ml/processing/input/code")}
    step = {
        "Name": name, "Type": "Processing",
        "Arguments": {
            "ProcessingResources": {"ClusterConfig": {
                "InstanceType": param("InstanceType"), "InstanceCount": 1, "VolumeSizeInGB": 10}},
            "AppSpecification": {
                "ImageUri": param("ImageUri"),
                "ContainerEntrypoint": ["python3", "/opt/ml/processing/input/code/" + script]},
            "RoleArn": param("RoleArn"),
            "ProcessingInputs": [code] + [
                {"InputName": n, "S3Input": s3_input(uri, path)} for n, uri, path in inputs],
            "ProcessingOutputConfig": {"Outputs": [
                {"OutputName": n, "S3Output": {"S3Uri": uri, "LocalPath": path, "S3UploadMode": "EndOfJob"}}
                for n, uri, path in outputs]},
            "StoppingCondition": {"MaxRuntimeInSeconds": 1200},
        },
    }
    if arguments:
        step["Arguments"]["AppSpecification"]["ContainerArguments"] = arguments
    step.update(extra or {})
    return step


def s3_input(uri, path):
    return {"S3Uri": uri, "LocalPath": path, "S3DataType": "S3Prefix", "S3InputMode": "File",
            "S3DataDistributionType": "FullyReplicated", "S3CompressionType": "None"}


def output_uri(step, name):
    return {"Get": "Steps.%s.ProcessingOutputConfig.Outputs['%s'].S3Output.S3Uri" % (step, name)}


def build_definition(defaults, model_package_group):
    """defaults: a value for every pipeline parameter except LabelNoise."""
    parameters = [{"Name": k, "Type": "String", "DefaultValue": v} for k, v in defaults.items()]
    parameters.append({"Name": "LabelNoise", "Type": "String", "DefaultValue": "0"})
    
    def run(*path):  # every pipeline run gets its own S3 folder
        return join(param("RunsUri"), {"Get": "Execution.PipelineExecutionId"}, *path)

    prepare = processing_step(
        "PrepareData", "prepare.py",
        [("data", param("DataUri"), "/opt/ml/processing/input/data")],
        [("train", run("train"), "/opt/ml/processing/output/train"),
         ("test", run("test"), "/opt/ml/processing/output/test")])

    # Training runs as a processing job: new AWS accounts start with a limit of
    # zero training jobs, and this small model trains in seconds.
    train = processing_step(
        "TrainModel", "train.py",
        [("train", output_uri("PrepareData", "train"), "/opt/ml/processing/input/train")],
        [("model", run("model"), "/opt/ml/processing/output/model")],
        arguments=["--run-id", {"Get": "Execution.PipelineExecutionId"}, "--label-noise", param("LabelNoise")])

    evaluate = processing_step(
        "EvaluateModel", "evaluate.py",
        [("model", output_uri("TrainModel", "model"), "/opt/ml/processing/input/model"),
         ("test", output_uri("PrepareData", "test"), "/opt/ml/processing/input/test")],
        [("evaluation", run("evaluation"), "/opt/ml/processing/output/evaluation")],
        {"PropertyFiles": [{"PropertyFileName": "Report", "OutputName": "evaluation",
                            "FilePath": "evaluation.json"}]})

    register = {
        "Name": "RegisterModel", "Type": "RegisterModel",
        "Arguments": {
            "ModelPackageGroupName": model_package_group,
            "ModelPackageDescription": "Ticket router that passed the quality gate: " + json.dumps(GATE),
            "ModelApprovalStatus": "PendingManualApproval",
            "ModelMetrics": {"ModelQuality": {"Statistics": {
                "ContentType": "application/json", "S3Uri": run("evaluation", "evaluation.json")}}},
            "InferenceSpecification": {
                "Containers": [{
                    "Image": param("ImageUri"),
                    "ModelDataUrl": join(output_uri("TrainModel", "model"), "model.tar.gz"),
                    "Environment": {"SAGEMAKER_PROGRAM": "inference.py",
                                    "SAGEMAKER_SUBMIT_DIRECTORY": "/opt/ml/model/code",
                                    "SAGEMAKER_MODEL_SERVER_WORKERS": "1"}}],
                "SupportedContentTypes": ["application/json"],
                "SupportedResponseMIMETypes": ["application/json"],
                "SupportedRealtimeInferenceInstanceTypes": ["ml.m5.large"],
                "SupportedTransformInstanceTypes": ["ml.m5.large"]},
        },
    }

    gate = {
        "Name": "QualityGate", "Type": "Condition",
        "Arguments": {
            # Every threshold in ml/gate.json must be met.
            "Conditions": [{
                "Type": "GreaterThanOrEqualTo",
                "LeftValue": {"Std:JsonGet": {
                    "PropertyFile": {"Get": "Steps.EvaluateModel.PropertyFiles.Report"},
                    "Path": "metrics.%s.value" % metric}},
                "RightValue": threshold} for metric, threshold in GATE.items()],
            "IfSteps": [register],
            "ElseSteps": [{"Name": "RejectModel", "Type": "Fail", "Arguments": {
                "ErrorMessage": "Quality gate failed. The model was not registered. Limits: " + json.dumps(GATE)}}],
        },
    }
    return {"Version": "2020-12-01", "Metadata": {}, "Parameters": parameters,
            "Steps": [prepare, train, evaluate, gate]}


def decide(definition, report):
    """Apply the pipeline's own QualityGate step to an evaluation report.

    Used by the local failure test, so it checks the real definition and not a
    second copy of the rules. Returns (names of the next steps, failed metrics).
    """
    args = next(s for s in definition["Steps"] if s["Type"] == "Condition")["Arguments"]
    failed = []
    for condition in args["Conditions"]:
        assert condition["Type"] == "GreaterThanOrEqualTo"
        value = report
        for key in condition["LeftValue"]["Std:JsonGet"]["Path"].split("."):
            value = value[key]
        if not value >= condition["RightValue"]:
            failed.append(condition["LeftValue"]["Std:JsonGet"]["Path"].split(".")[1])
    return [s["Name"] for s in args["ElseSteps" if failed else "IfSteps"]], failed
