"""Print "PROVIDER REGION MODEL" for the first model that writes a valid note.

Bedrock is tried first. Some new AWS accounts start with a Bedrock allowance of
zero, so if nothing answers, this asks for a free Google Gemini key instead.
The key is typed hidden and stored encrypted in AWS Parameter Store.
"""
import getpass
import json
import pathlib
import sys

ROOT = pathlib.Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT), str(ROOT / "ml"), str(ROOT / "app")]
from botocore.exceptions import BotoCoreError, ClientError  # noqa: E402
from common import CONFIG, session  # noqa: E402
from masking import mask  # noqa: E402
from models import KEY_PARAMETER, BedrockModel, GeminiModel, IncompleteReply, ModelUnavailable  # noqa: E402
from triage import ask_model  # noqa: E402
from validation import RejectedOutput, validate  # noqa: E402

TOKENS = CONFIG["max_reply_tokens"]
MAX_REFUSED = 3  # this many refusals in a row means that the region is closed to us
REFUSALS = ("ThrottlingException", "AccessDeniedException")


def say(*words):
    print(*words, file=sys.stderr, flush=True)


def works(model, name, text):
    """Return None when the model writes a valid note, or the reason why not."""
    try:
        validate(ask_model(model, text), text)
    except (ModelUnavailable, IncompleteReply, RejectedOutput) as error:
        say("  no:", name, "-", error)
        return str(error)
    return None


def find_bedrock(sess, text):
    for region in dict.fromkeys([sess.region_name] + CONFIG["bedrock_regions"]):
        try:
            listed = sess.client("bedrock", region_name=region).list_foundation_models(
                byInferenceType="ON_DEMAND", byOutputModality="TEXT")["modelSummaries"]
        except (ClientError, BotoCoreError) as error:
            say("  no:", region, "-", type(error).__name__)
            continue
        refused = 0
        for name in dict.fromkeys(CONFIG["bedrock_preferred"] + [m["modelId"] for m in listed]):
            problem = works(BedrockModel(sess, region, name, TOKENS, attempts=1), region + " " + name, text)
            if problem is None:
                return "bedrock", region, name
            refused = refused + 1 if problem in REFUSALS else 0
            if refused == MAX_REFUSED:
                break
    return None


def stored_key(sess):
    try:
        return sess.client("ssm").get_parameter(Name=KEY_PARAMETER, WithDecryption=True)["Parameter"]["Value"]
    except ClientError:
        return None


def find_gemini(sess, text):
    key = stored_key(sess)  # from an earlier setup run
    if key:
        say("Using the Gemini key saved earlier.")
        return try_gemini(sess, text, key) or ask_for_key(sess, text)
    return ask_for_key(sess, text)


def ask_for_key(sess, text):
    say("\nBedrock is not open to this account yet, so a free Google Gemini key is needed.")
    say("Create one at https://aistudio.google.com/apikey and paste it here. It stays hidden.")
    key = getpass.getpass("Gemini key (or press Enter to stop): ").strip()
    return try_gemini(sess, text, key) if key else None


def try_gemini(sess, text, key):
    for name in CONFIG["gemini_models"]:
        if works(GeminiModel(key, name, TOKENS, attempts=1), name, text) is None:
            sess.client("ssm").put_parameter(Name=KEY_PARAMETER, Value=key, Type="SecureString", Overwrite=True)
            return "gemini", "global", name
    return None


def main():
    sess = session()
    ticket = json.loads((ROOT / "data" / "demo_tickets.json").read_text())[0]
    text = mask(ticket["text"], ticket["customer_name"])[0]
    found = find_bedrock(sess, text) or find_gemini(sess, text)
    if not found:
        sys.exit(1)
    print(*found)


if __name__ == "__main__":
    main()
