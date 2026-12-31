"""The foundation model behind one small interface: ask(system, text) -> reply.

Amazon Bedrock is the first choice. Google Gemini is the alternative for new
AWS accounts whose Bedrock allowance is still zero. Both are managed services.
"""
import json
import urllib.error
import urllib.request

from botocore.config import Config
from botocore.exceptions import BotoCoreError, ClientError

KEY_PARAMETER = "/ticket-triage/gemini-api-key"  # encrypted, in AWS Parameter Store
NOWHERE = "https://127.0.0.1:9"  # nothing answers here, so the outage demo gets a real error


class ModelUnavailable(Exception):
    """The service could not be reached or refused the call."""


class IncompleteReply(Exception):
    """The model answered, but it did not finish normally."""


class BedrockModel:
    def __init__(self, session, region, model, max_tokens, attempts=2, down=False):
        self.client = session.client(
            "bedrock-runtime", region_name=region, endpoint_url=NOWHERE if down else None,
            config=Config(connect_timeout=5, read_timeout=30, retries={"total_max_attempts": attempts}))
        self.model, self.max_tokens = model, max_tokens

    def ask(self, system, text):
        try:
            response = self.client.converse(
                modelId=self.model, system=[{"text": system}],
                messages=[{"role": "user", "content": [{"text": text}]}],
                inferenceConfig={"maxTokens": self.max_tokens, "temperature": 0})
        except ClientError as error:
            raise ModelUnavailable(error.response["Error"]["Code"])
        except BotoCoreError as error:
            raise ModelUnavailable(type(error).__name__)
        if response["stopReason"] != "end_turn":
            raise IncompleteReply(response["stopReason"])
        return "".join(c["text"] for c in response["output"]["message"]["content"] if "text" in c)


class GeminiModel:
    HARMS = ["HARM_CATEGORY_HARASSMENT", "HARM_CATEGORY_HATE_SPEECH",
             "HARM_CATEGORY_SEXUALLY_EXPLICIT", "HARM_CATEGORY_DANGEROUS_CONTENT"]

    def __init__(self, key, model, max_tokens, attempts=2, down=False):
        host = NOWHERE if down else "https://generativelanguage.googleapis.com"
        self.url = "%s/v1beta/models/%s:generateContent" % (host, model)
        self.key, self.max_tokens, self.attempts = key, max_tokens, attempts

    def ask(self, system, text):
        body = json.dumps({
            "systemInstruction": {"parts": [{"text": system}]},
            "contents": [{"role": "user", "parts": [{"text": text}]}],
            "generationConfig": {"temperature": 0, "maxOutputTokens": self.max_tokens,
                                 "responseMimeType": "application/json"},
            "safetySettings": [{"category": h, "threshold": "BLOCK_MEDIUM_AND_ABOVE"} for h in self.HARMS],
        }).encode()
        # The key goes in a header, never in the address, so it cannot end up in a log.
        request = urllib.request.Request(self.url, data=body, headers={
            "Content-Type": "application/json", "x-goog-api-key": self.key})
        for attempt in range(1, self.attempts + 1):
            try:
                with urllib.request.urlopen(request, timeout=30) as response:
                    reply = json.loads(response.read())
                break
            except urllib.error.HTTPError as error:
                if error.code < 500 or attempt == self.attempts:
                    raise ModelUnavailable("HTTP %d" % error.code)
            except (OSError, ValueError) as error:
                if attempt == self.attempts:
                    raise ModelUnavailable(type(error).__name__)
        candidate = (reply.get("candidates") or [{}])[0]
        if candidate.get("finishReason") != "STOP":
            raise IncompleteReply(str(candidate.get("finishReason", "blocked by Gemini")))
        return "".join(p.get("text", "") for p in candidate.get("content", {}).get("parts", []) if not p.get("thought"))


def load(session, provider, region, model, max_tokens, down=False):
    if provider == "bedrock":
        return BedrockModel(session, region, model, max_tokens, down=down)
    key = session.client("ssm").get_parameter(Name=KEY_PARAMETER, WithDecryption=True)["Parameter"]["Value"]
    return GeminiModel(key, model, max_tokens, down=down)
