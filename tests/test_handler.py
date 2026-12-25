import io
import json

import pytest

from app import handler as h

TICKET = {"ticket_id": "TCK-1", "subject": "Problem with Billing",
          "body": "Payments fail with error 500. Contact nimal@example.com"}
GOOD = {"summary": "Payments fail with error 500.", "suggested_reply": "Hello, we are looking into the payment errors."}


class Fake:
    def __init__(self):
        self.calls = []
        self.fail = set()
        self.output = json.dumps(GOOD)
        self.stop = "end_turn"
        self.prediction = {"priority": "high", "confidence": 0.9}

    def _call(self, name, kwargs):
        self.calls.append((name, kwargs))
        if name in self.fail:
            raise TimeoutError(name)

    def apply_guardrail(self, **k):
        self._call("pii", k)
        return {"action": "NONE", "outputs": []}

    def invoke_endpoint(self, **k):
        self._call("sagemaker", k)
        return {"Body": io.BytesIO(json.dumps(self.prediction).encode())}

    def converse(self, **k):
        self._call("bedrock", k)
        return {"stopReason": self.stop, "output": {"message": {"content": [{"text": self.output}]}}}

    def called(self, name):
        return [k for n, k in self.calls if n == name]


@pytest.fixture
def aws(monkeypatch):
    fake = Fake()
    monkeypatch.setattr(h, "client", lambda *_: fake)
    for k, v in {"ENDPOINT_NAME": "e", "FM_MODEL_ID": "m", "GUARDRAIL_ID": "g", "GUARDRAIL_VERSION": "1",
                 "PII_GUARDRAIL_ID": "p", "PII_GUARDRAIL_VERSION": "1"}.items():
        monkeypatch.setenv(k, v)
    monkeypatch.delenv("SIMULATE_FM_FAILURE", raising=False)
    return fake


def post(ticket=TICKET):
    r = h.handler({"body": ticket if isinstance(ticket, str) else json.dumps(ticket)}, None)
    return r["statusCode"], json.loads(r["body"])


def test_success(aws):
    status, body = post()
    assert status == 200 and body["queue"] == "high-priority"
    assert body["assistant"]["status"] == "ok" and body["assistant"]["summary"] == GOOD["summary"]


def test_no_model_receives_raw_pii(aws):
    post()
    assert aws.called("sagemaker") and aws.called("bedrock")
    assert "nimal@example.com" not in str(aws.calls)


def test_guardrail_is_always_attached(aws):
    post()
    assert aws.called("bedrock")[0]["guardrailConfig"] == {"guardrailIdentifier": "g", "guardrailVersion": "1"}


def test_fm_outage_still_prioritises(aws):
    aws.fail = {"bedrock"}
    status, body = post()
    assert status == 200 and body["queue"] == "high-priority"
    assert body["assistant"]["status"] == "unavailable" and body["assistant"]["summary"] is None


def test_demo_switch(aws, monkeypatch):
    monkeypatch.setenv("SIMULATE_FM_FAILURE", "true")
    assert post()[1]["assistant"]["status"] == "unavailable" and not aws.called("bedrock")


def test_pii_check_outage_fails_closed(aws):
    aws.fail = {"pii"}
    _, body = post()
    assert body["assistant"]["status"] == "skipped" and not aws.called("bedrock")
    assert body["priority"]["status"] == "ok"


def test_priority_outage_goes_to_manual_triage(aws):
    aws.fail = {"sagemaker"}
    _, body = post()
    assert body["queue"] == "manual-triage" and body["assistant"]["status"] == "ok"


def test_low_confidence_goes_to_manual_triage(aws):
    aws.prediction = {"priority": "low", "confidence": 0.4}
    assert post()[1]["queue"] == "manual-triage"


@pytest.mark.parametrize("stop", ["guardrail_intervened", "max_tokens"])
def test_abnormal_stop_is_withheld(aws, stop):
    aws.stop = stop
    assert post()[1]["assistant"]["status"] == "withheld"


@pytest.mark.parametrize("output", [
    "not json", "[]", '{"summary": "x"}',
    json.dumps({**GOOD, "extra": "x"}),
    json.dumps({**GOOD, "summary": ""}),
    json.dumps({**GOOD, "suggested_reply": "x" * 5000}),
    json.dumps({**GOOD, "suggested_reply": "Write to help@example.com"}),
    json.dumps({**GOOD, "suggested_reply": "See https://evil.example"}),
    json.dumps({**GOOD, "suggested_reply": "<script>alert()</script>"}),
    json.dumps({**GOOD, "suggested_reply": "We will fully refund you."}),
    json.dumps({**GOOD, "suggested_reply": "Please send us your password."}),
    json.dumps({**GOOD, "suggested_reply": "This will be fixed in 24 hours."}),
])
def test_unsafe_output_never_reaches_the_user(aws, output):
    aws.output = output
    a = post()[1]["assistant"]
    assert a["status"] == "withheld" and a["summary"] is None and a["suggested_reply"] is None


def test_fenced_json_is_accepted(aws):
    aws.output = f"```json\n{json.dumps(GOOD)}\n```"
    assert post()[1]["assistant"]["status"] == "ok"


@pytest.mark.parametrize("bad", ["", "{", "[]", {}, {**TICKET, "body": ""}, {**TICKET, "body": "x" * 4001},
                                 {**TICKET, "ticket_id": "nimal@example.com"}])
def test_bad_requests(aws, bad):
    assert post(bad)[0] == 400 and not aws.calls
