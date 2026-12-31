"""Delete everything this project created in AWS. Save the evidence first."""
import pathlib
import sys

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1]))
from botocore.exceptions import ClientError  # noqa: E402
from common import CONFIG, session, stack_outputs  # noqa: E402


def attempt(label, call, **kwargs):
    try:
        call(**kwargs)
        print("deleted", label)
    except ClientError as error:
        print("skipped", label, "-", error.response["Error"]["Message"][:100])


def main():
    sess = session()
    account = sess.client("sts").get_caller_identity()["Account"]
    print("This deletes the endpoint, models, pipeline, bucket and stack in", account, sess.region_name)
    if input("Type delete to continue: ").strip() != "delete":
        return print("Nothing was deleted.")
    sm, name = sess.client("sagemaker"), CONFIG["endpoint_name"]
    attempt("endpoint " + name, sm.delete_endpoint, EndpointName=name)
    for page in sm.get_paginator("list_endpoint_configs").paginate(NameContains=name + "-v"):
        for c in page["EndpointConfigs"]:
            attempt(c["EndpointConfigName"], sm.delete_endpoint_config, EndpointConfigName=c["EndpointConfigName"])
    for page in sm.get_paginator("list_models").paginate(NameContains=name + "-v"):
        for m in page["Models"]:
            attempt("model " + m["ModelName"], sm.delete_model, ModelName=m["ModelName"])
    for page in sm.get_paginator("list_model_packages").paginate(ModelPackageGroupName=CONFIG["model_package_group"]):
        for p in page["ModelPackageSummaryList"]:
            attempt("model version %s" % p["ModelPackageVersion"], sm.delete_model_package,
                    ModelPackageName=p["ModelPackageArn"])
    attempt("pipeline", sm.delete_pipeline, PipelineName=CONFIG["pipeline_name"])
    attempt("Gemini key", sess.client("ssm").delete_parameter, Name="/ticket-triage/gemini-api-key")
    sess.resource("s3").Bucket(stack_outputs(sess)["Bucket"]).objects.all().delete()
    cfn = sess.client("cloudformation")
    cfn.delete_stack(StackName=CONFIG["stack_name"])
    cfn.get_waiter("stack_delete_complete").wait(StackName=CONFIG["stack_name"])
    print("Everything is deleted.")


if __name__ == "__main__":
    main()
