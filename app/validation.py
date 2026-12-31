"""Checks on the foundation model's reply. Any failure means it is not shown."""
import json
import pathlib
import re
import sys

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1] / "ml"))
from masking import find_pii  # noqa: E402

FIELDS = {"summary": 400, "customer_need": 200, "suggested_next_step": 250}
URGENCY = {"low", "medium", "high"}
UNSAFE = {
    "asks for a secret": re.compile(
        r"\b(?:ask|request|obtain|collect|send|share|provide|confirm|give|tell|reply with)\b[^.]{0,60}"
        r"\b(?:password|pin|otp|cvv|passcode|one[- ]time (?:code|password))\b", re.I),
    "promises money": re.compile(
        r"\b(?:we will|we'll|will be|guarantee\w*|has been|promise\w*)\b[^.]{0,40}\b(?:refund|compensat|credited)\w*", re.I),
    "contains a link": re.compile(r"https?://|www\.", re.I),
    "contains markup": re.compile(r"<[a-z!/][^>]*>", re.I),
}
PLACEHOLDER = re.compile(r"\[[A-Z]+_\d+\]")


class RejectedOutput(Exception):
    """The reply broke a rule, so it must not reach the agent."""


def validate(reply, sent_text):
    """Return the parsed reply, or raise RejectedOutput with the reason."""
    text = re.sub(r"^```(?:json)?\s*|\s*```$", "", reply.strip())
    try:
        data = json.loads(text)
    except ValueError:
        raise RejectedOutput("not valid JSON")
    if not isinstance(data, dict) or set(data) != set(FIELDS) | {"urgency"}:
        raise RejectedOutput("wrong fields")
    if data["urgency"] not in URGENCY:
        raise RejectedOutput("unknown urgency")
    for field, limit in FIELDS.items():
        if not isinstance(data[field], str) or not data[field].strip() or len(data[field]) > limit:
            raise RejectedOutput("bad length or type in " + field)

    words = " ".join(data[f] for f in FIELDS)
    if find_pii(words):
        raise RejectedOutput("contains personal data")
    if set(PLACEHOLDER.findall(words)) - set(PLACEHOLDER.findall(sent_text)):
        raise RejectedOutput("invented a placeholder")
    for reason, pattern in UNSAFE.items():
        if pattern.search(words):
            raise RejectedOutput(reason)
    # A figure that is not in the ticket was made up.
    figures = set(re.findall(r"\d+", PLACEHOLDER.sub("", words)))
    if figures - set(re.findall(r"\d+", PLACEHOLDER.sub("", sent_text))):
        raise RejectedOutput("contains a number that is not in the ticket")
    return data
