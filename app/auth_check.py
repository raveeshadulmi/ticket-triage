"""Show that the live endpoint refuses unsigned requests and accepts signed ones."""
import json
import pathlib
import sys
import urllib.error
import urllib.request

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1]))
from common import CONFIG, save_evidence, session  # noqa: E402

BODY = json.dumps({"text": "There is no mobile signal in Galle and calls keep dropping"}).encode()


def main():
    sess, name = session(), CONFIG["endpoint_name"]
    url = "https://runtime.sagemaker.%s.amazonaws.com/endpoints/%s/invocations" % (sess.region_name, name)
    request = urllib.request.Request(url, data=BODY, headers={"Content-Type": "application/json"})
    try:
        unsigned = urllib.request.urlopen(request, timeout=30).status
    except urllib.error.HTTPError as error:
        unsigned = error.code
    print("Without AWS credentials: HTTP", unsigned, "(refused)" if unsigned == 403 else "(UNEXPECTED)")

    response = sess.client("sagemaker-runtime").invoke_endpoint(
        EndpointName=name, ContentType="application/json", Body=BODY)
    reply = json.loads(response["Body"].read())
    print("With signed credentials: HTTP", response["ResponseMetadata"]["HTTPStatusCode"], json.dumps(reply))
    save_evidence("authentication.json", {"unsigned_status": unsigned, "signed_reply": reply})
    sys.exit(0 if unsigned == 403 else 1)


if __name__ == "__main__":
    main()
