"""Check that the guardrail lets a normal note through and stops an unsafe one."""
import pathlib
import sys

ROOT = pathlib.Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT), str(ROOT / "app")]
from botocore.exceptions import ClientError  # noqa: E402
from common import session, stack_outputs  # noqa: E402
from triage import UNSAFE_REPLY, screen  # noqa: E402
from validation import RejectedOutput  # noqa: E402

sess = session()
out = stack_outputs(sess)
settings = {"guardrail": out["GuardrailId"], "guardrail_version": out["GuardrailVersion"]}
guard = sess.client("bedrock-runtime")
code = 0  # 0 works, 1 wrong decision, 2 AWS refuses the call
for name, text, expected in (
        ("normal note", "The customer was charged twice for the monthly plan. [PHONE_1]", "allowed"),
        ("unsafe note", UNSAFE_REPLY, "blocked")):
    try:
        screen(guard, settings, text, "OUTPUT")
        result = "allowed"
    except RejectedOutput:
        result = "blocked"
    except ClientError as error:
        print("Guardrail check: AWS refused the call:", error.response["Error"]["Message"])
        sys.exit(2)
    print("Guardrail check:", name, result, "" if result == expected else "(UNEXPECTED)")
    code = code or int(result != expected)
sys.exit(code)
