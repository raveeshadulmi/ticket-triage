"""Show a registered model's scores and approve or reject it. A person runs this.

  python3 scripts/approve.py                  list the versions
  python3 scripts/approve.py 1                review version 1
"""
import json
import pathlib
import sys

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1]))
from common import CONFIG, session  # noqa: E402


def versions(sm):
    pages = sm.get_paginator("list_model_packages").paginate(
        ModelPackageGroupName=CONFIG["model_package_group"], SortBy="CreationTime", SortOrder="Descending")
    return [p for page in pages for p in page["ModelPackageSummaryList"]]


def main():
    sess = session()
    sm = sess.client("sagemaker")
    found = versions(sm)
    if len(sys.argv) < 2:
        for p in found:
            print("version %-3s %-22s %s" % (p["ModelPackageVersion"], p["ModelApprovalStatus"], p["CreationTime"]))
        return print("" if found else "No versions yet. Run the training pipeline first.")
    match = [p for p in found if p["ModelPackageVersion"] == int(sys.argv[1])]
    if not match:
        raise SystemExit("There is no version " + sys.argv[1])
    package = sm.describe_model_package(ModelPackageName=match[0]["ModelPackageArn"])
    uri = package["ModelMetrics"]["ModelQuality"]["Statistics"]["S3Uri"]
    bucket, key = uri[len("s3://"):].split("/", 1)
    print("Version", sys.argv[1], "is", package["ModelApprovalStatus"])
    print(json.dumps(json.loads(sess.client("s3").get_object(Bucket=bucket, Key=key)["Body"].read()), indent=2))
    answer = input("Type approve, reject or anything else to leave it: ").strip().lower()
    status = {"approve": "Approved", "reject": "Rejected"}.get(answer)
    if not status:
        return print("No change.")
    reason = input("Reason (saved with the model): ").strip() or "No reason given"
    sm.update_model_package(ModelPackageArn=package["ModelPackageArn"], ModelApprovalStatus=status,
                            ApprovalDescription=reason[:1024])
    print("Version", sys.argv[1], "is now", status)


if __name__ == "__main__":
    main()
