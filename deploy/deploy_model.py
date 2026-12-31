"""Release an approved model version to the endpoint and verify it.

  python deploy/deploy_model.py               newest approved version
  python deploy/deploy_model.py --version 1   that version (this is the rollback)

If the new version fails its live check, the previous one is put back.
"""
import argparse
import json
import pathlib
import sys
import time

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1]))
from common import CONFIG, save_evidence, session, stack_outputs  # noqa: E402

SMOKE_TESTS = [
    ("I was charged twice on this month's bill and want a refund", "billing"),
    ("The fibre router has a red light and the home wifi is down", "broadband"),
    ("The handset I bought last week does not charge, I want to claim warranty", "device_support"),
    ("There is no mobile signal in Kandy and calls keep dropping", "mobile_network"),
    ("I lost my SIM card and need a replacement SIM", "sim_account"),
]
MIN_SMOKE_PASSES = 4


def select_package(sm, group, version=None):
    """Return the approved package to release. Anything not approved is refused."""
    packages = [p for page in sm.get_paginator("list_model_packages").paginate(ModelPackageGroupName=group)
                for p in page["ModelPackageSummaryList"]]
    if version is not None:
        packages = [p for p in packages if p["ModelPackageVersion"] == version]
        if not packages:
            raise SystemExit("Version %s does not exist" % version)
    approved = [p for p in packages if p["ModelApprovalStatus"] == "Approved"]
    if not approved:
        raise SystemExit("Refusing to deploy: no approved model version found")
    return max(approved, key=lambda p: p["ModelPackageVersion"])


def live_config(sm, endpoint):
    try:
        return sm.describe_endpoint(EndpointName=endpoint)["EndpointConfigName"]
    except sm.exceptions.ClientError as error:
        if "Could not find" in str(error):
            return None
        raise


def switch(sm, endpoint, config):
    """Point the endpoint at a configuration and wait until it is live."""
    current = live_config(sm, endpoint)
    if current and sm.describe_endpoint(EndpointName=endpoint)["EndpointStatus"] == "Failed":
        sm.delete_endpoint(EndpointName=endpoint)  # a failed endpoint cannot be updated
        while live_config(sm, endpoint):
            time.sleep(5)
        current = None
    if current is None:
        sm.create_endpoint(EndpointName=endpoint, EndpointConfigName=config)
    else:
        sm.update_endpoint(EndpointName=endpoint, EndpointConfigName=config)
    while True:
        time.sleep(15)
        state = sm.describe_endpoint(EndpointName=endpoint)
        print("endpoint", state["EndpointStatus"], flush=True)
        if state["EndpointStatus"] == "InService":
            return state["EndpointConfigName"] == config
        if state["EndpointStatus"] == "Failed":
            print(state.get("FailureReason"))
            return False


def verify(sm, runtime, endpoint, package_arn):
    """Check which package is live, then send signed test tickets."""
    config = sm.describe_endpoint_config(EndpointConfigName=live_config(sm, endpoint))
    model = sm.describe_model(ModelName=config["ProductionVariants"][0]["ModelName"])
    container = model.get("PrimaryContainer") or model["Containers"][0]
    package = sm.describe_model_package(ModelPackageName=package_arn)
    artifact = package["InferenceSpecification"]["Containers"][0]["ModelDataUrl"]

    results = []
    for text, expected in SMOKE_TESTS:
        reply = json.loads(runtime.invoke_endpoint(
            EndpointName=endpoint, ContentType="application/json", Body=json.dumps({"text": text}))["Body"].read())
        results.append({"text": text, "expected": expected, "team": reply["team"],
                        "confidence": reply["confidence"], "run_id": reply["run_id"]})
    checks = {
        "package_is_live": container.get("ModelPackageName") == package_arn,
        # The reply names the pipeline run, which is also in the artifact path.
        "reply_comes_from_this_model": all(r["run_id"] in artifact.split("/") for r in results),
        "smoke_tests": sum(r["team"] == r["expected"] for r in results) >= MIN_SMOKE_PASSES,
    }
    return all(checks.values()), {"checks": checks, "results": results}


def main():
    p = argparse.ArgumentParser()
    p.add_argument("--version", type=int)
    a = p.parse_args()
    sess = session()
    sm, runtime = sess.client("sagemaker"), sess.client("sagemaker-runtime")
    endpoint = CONFIG["endpoint_name"]
    package = select_package(sm, CONFIG["model_package_group"], a.version)
    version, arn = package["ModelPackageVersion"], package["ModelPackageArn"]
    previous = live_config(sm, endpoint)
    print("Deploying version", version, "| previous configuration:", previous)

    name = "%s-v%s-%s" % (endpoint, version, time.strftime("%Y%m%d%H%M%S"))
    sm.create_model(ModelName=name, ExecutionRoleArn=stack_outputs(sess)["SageMakerRoleArn"],
                    Containers=[{"ModelPackageName": arn}])
    sm.create_endpoint_config(EndpointConfigName=name, ProductionVariants=[{
        "VariantName": "live", "ModelName": name,
        "ServerlessConfig": {"MemorySizeInMB": CONFIG["serverless_memory_mb"],
                             "MaxConcurrency": CONFIG["serverless_max_concurrency"]}}])
    ok, details = switch(sm, endpoint, name), {}
    if ok:
        try:
            ok, details = verify(sm, runtime, endpoint, arn)
        except Exception as error:  # a model that cannot answer must not stay live
            ok, details = False, {"error": str(error)}
    print(json.dumps(details, indent=2))

    restored = False
    if not ok and previous:
        print("Check failed. Putting back", previous)
        # SageMaker itself keeps the old one when an update cannot start.
        restored = live_config(sm, endpoint) == previous or switch(sm, endpoint, previous)
    save_evidence("deployment.json", {
        "endpoint": endpoint, "version": version, "package": arn, "configuration": name,
        "previous_configuration": previous, "verified": ok, "previous_restored": restored, **details})
    if not ok:
        raise SystemExit("Deployment failed" + (", previous version restored" if restored else ""))
    print("Version", version, "is live and verified.")


if __name__ == "__main__":
    main()
