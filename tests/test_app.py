"""Foundation model checks, safe failure, and the deployment rules."""
import io
import json
import pathlib

import boto3
import pytest
from botocore.stub import Stubber

import models
import triage
from deploy import deploy_model
from validation import RejectedOutput, validate

ROOT = pathlib.Path(__file__).resolve().parents[1]
TICKETS = {t["ticket_id"]: t for t in json.loads((ROOT / "data" / "demo_tickets.json").read_text())}
SETTINGS = {"guardrail": "g", "guardrail_version": "1"}
GOOD = {"summary": "The customer was charged twice for the monthly plan.",
        "customer_need": "The customer wants the extra charge corrected.",
        "suggested_next_step": "Check the last two charges on the account.", "urgency": "medium"}


def client(name, **kw):
    return boto3.client(name, region_name="ap-south-1", aws_access_key_id="test",
                        aws_secret_access_key="test", **kw)


class Router:
    def __init__(self, team="billing", confidence=0.9):
        self.reply = {"team": team, "confidence": confidence, "run_id": "r"}

    def invoke_endpoint(self, **request):
        self.sent = request["Body"]
        return {"Body": io.BytesIO(json.dumps(self.reply).encode())}


class Model:
    def __init__(self, reply=GOOD):
        self.reply = reply if isinstance(reply, str) else json.dumps(reply)

    def ask(self, system, text):
        self.sent = text
        return self.reply


class Guard:
    """Stands in for the Bedrock guardrail and blocks the given direction."""
    def __init__(self, block=None):
        self.block, self.seen = block, []

    def apply_guardrail(self, source, content, **_):
        self.seen.append(source)
        return {"action": "GUARDRAIL_INTERVENED" if source == self.block else "NONE"}


def run(ticket="D1", router=None, model=None, guard=None, **kw):
    return triage.triage(TICKETS[ticket], router or Router(), model or Model(), guard or Guard(),
                         SETTINGS, "endpoint", **kw)


def test_normal_ticket_and_no_personal_data_leaves():
    router, model = Router(), Model()
    result = run(router=router, model=model)
    assert result["routing"]["team"] == "billing" and result["summary"]["source"] == "foundation model"
    assert not result["needs_person"]
    for secret in ("Nimal", "Perera", "000812644V", "000 1234", "example.com"):
        assert secret not in router.sent and secret not in model.sent


@pytest.mark.parametrize("change,reason", [
    ({"suggested_next_step": "Ask the customer to share their password."}, "secret"),
    ({"suggested_next_step": "Tell the customer we will refund the money today."}, "money"),
    ({"summary": "Call the customer on 070 000 1234."}, "personal data"),
    ({"summary": "The customer lost 5000 rupees."}, "number"),
    ({"summary": "See https://example.com"}, "link"),
    ({"urgency": "extreme"}, "urgency"),
    ({"extra": "field"}, "fields"),
    ({"summary": ""}, "length"),
])
def test_bad_replies_never_reach_the_agent(change, reason):
    with pytest.raises(RejectedOutput, match=reason):
        validate(json.dumps({**GOOD, **change}), "charged twice")
    result = run(model=Model({**GOOD, **change}))
    assert result["summary"]["source"] == "template" and result["needs_person"]


def test_guardrail_screens_both_directions():
    guard, model = Guard(), Model()
    run(guard=guard)
    assert guard.seen == ["INPUT", "OUTPUT"]
    assert "ticket" in run(guard=Guard("INPUT"), model=model)["summary"]["reason"]
    assert not hasattr(model, "sent")  # a blocked ticket never reaches the model
    result = run(guard=Guard("OUTPUT"))
    assert result["summary"]["source"] == "template" and "guardrail" in result["summary"]["reason"]


def test_without_a_guardrail_the_other_checks_still_block():
    guard, off = Guard("OUTPUT"), {"guardrail": "none", "guardrail_version": "none"}
    good = triage.summarise(Model(), guard, off, "charged twice", "billing")
    bad = triage.summarise(Model(), guard, off, "charged twice", "billing", unsafe_demo=True)
    assert guard.seen == [] and good["source"] == "foundation model" and bad["source"] == "template"


def test_reply_that_is_not_json_falls_back():
    assert run(model=Model("Sure! Here you go"))["summary"]["source"] == "template"


def test_unsafe_demo_is_blocked():
    result = run(unsafe_demo=True)
    assert result["summary"]["source"] == "template" and "secret" in result["summary"]["reason"]


def bedrock_model(**kw):
    session = boto3.Session(region_name="ap-south-1", aws_access_key_id="test", aws_secret_access_key="test")
    return models.BedrockModel(session, "ap-south-1", "m", 100, **kw)


@pytest.mark.parametrize("make", [lambda: bedrock_model(down=True),
                                  lambda: models.GeminiModel("key", "m", 100, down=True)])
def test_real_connection_failure_still_routes_the_ticket(make):
    result = run(model=make())
    assert result["routing"]["team"] == "billing" and result["needs_person"]
    assert result["summary"]["reason"].startswith("foundation model unavailable")


def test_bedrock_calls_match_the_api():
    model = bedrock_model()
    reply = {"output": {"message": {"role": "assistant", "content": [
                 {"reasoningContent": {"reasoningText": {"text": "thinking"}}}, {"text": "answer"}]}},
             "stopReason": "end_turn", "usage": {"inputTokens": 1, "outputTokens": 1, "totalTokens": 2},
             "metrics": {"latencyMs": 1}}
    with Stubber(model.client) as stub:
        stub.add_response("converse", reply)
        assert model.ask("system", "text") == "answer"
        stub.add_response("converse", {**reply, "stopReason": "max_tokens"})
        with pytest.raises(models.IncompleteReply):
            model.ask("system", "text")
        stub.add_client_error("converse", "ThrottlingException")
        with pytest.raises(models.ModelUnavailable, match="ThrottlingException"):
            model.ask("system", "text")


def test_gemini_reply_key_and_block(monkeypatch):
    sent, replies = [], [
        {"candidates": [{"finishReason": "STOP", "content": {"parts": [
            {"text": "thinking", "thought": True}, {"text": "answer"}]}}]},
        {"promptFeedback": {"blockReason": "SAFETY"}}]

    def urlopen(request, timeout):
        sent.append(request)
        return io.BytesIO(json.dumps(replies.pop(0)).encode())

    monkeypatch.setattr(models.urllib.request, "urlopen", urlopen)
    model = models.GeminiModel("secret-key", "m", 100)
    assert model.ask("system", "text") == "answer"
    assert "secret-key" not in sent[0].full_url and "secret-key" not in sent[0].data.decode()
    with pytest.raises(models.IncompleteReply):
        model.ask("system", "text")


def test_guardrail_request_matches_the_api_and_fails_closed():
    guard = client("bedrock-runtime")
    with Stubber(guard) as stub:
        stub.add_response("apply_guardrail", {"action": "NONE", "outputs": [], "assessments": [], "usage": {
            "topicPolicyUnits": 1, "contentPolicyUnits": 1, "wordPolicyUnits": 0, "sensitiveInformationPolicyUnits": 1,
            "sensitiveInformationPolicyFreeUnits": 0, "contextualGroundingPolicyUnits": 0}})
        triage.screen(guard, SETTINGS, "text", "OUTPUT")
        stub.add_client_error("apply_guardrail", "ThrottlingException")
        assert run(guard=guard)["summary"]["source"] == "template"


def test_router_down_or_unsure_goes_to_a_person():
    down = client("sagemaker-runtime", endpoint_url="https://127.0.0.1:9", config=triage.LIMITS)
    assert run(router=down)["routing"]["team"] == "manual_triage"
    assert run(router=Router(confidence=0.3))["routing"]["team"] == "manual_triage"


class Registry:
    """A small stand-in for the parts of SageMaker that the deployment uses."""
    def __init__(self, *statuses):
        self.packages = [{"ModelPackageVersion": n, "ModelPackageArn": "arn/%d" % n, "ModelApprovalStatus": s}
                         for n, s in enumerate(statuses, 1)]

    def get_paginator(self, _):
        return self

    def paginate(self, **_):
        return [{"ModelPackageSummaryList": self.packages}]


def test_only_approved_versions_can_be_deployed():
    registry = Registry("Approved", "Approved", "PendingManualApproval", "Rejected")
    assert deploy_model.select_package(registry, "g")["ModelPackageVersion"] == 2
    assert deploy_model.select_package(registry, "g", 1)["ModelPackageVersion"] == 1  # rollback
    for version in (3, 4, 9):
        with pytest.raises(SystemExit):
            deploy_model.select_package(registry, "g", version)
    with pytest.raises(SystemExit):
        deploy_model.select_package(Registry("PendingManualApproval"), "g")


class Live(Registry):
    def __init__(self, package="arn/1"):
        super().__init__("Approved")
        self.package = package

    def describe_endpoint(self, **_):
        return {"EndpointConfigName": "c", "EndpointStatus": "InService"}

    def describe_endpoint_config(self, **_):
        return {"ProductionVariants": [{"ModelName": "m"}]}

    def describe_model(self, **_):
        return {"Containers": [{"ModelPackageName": self.package}]}

    def describe_model_package(self, **_):
        return {"InferenceSpecification": {"Containers": [{"ModelDataUrl": "s3://b/runs/r/model/model.tar.gz"}]}}


class Perfect:
    def invoke_endpoint(self, Body, **_):
        team = dict(deploy_model.SMOKE_TESTS)[json.loads(Body)["text"]]
        return {"Body": io.BytesIO(json.dumps({"team": team, "confidence": 1, "run_id": "r"}).encode())}


def test_verification_catches_the_wrong_package_and_wrong_answers():
    assert deploy_model.verify(Live(), Perfect(), "e", "arn/1")[0]
    assert not deploy_model.verify(Live("arn/2"), Perfect(), "e", "arn/1")[0]
    assert not deploy_model.verify(Live(), Router("billing"), "e", "arn/1")[0]
