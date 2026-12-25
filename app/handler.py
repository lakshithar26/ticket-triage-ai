"""POST /tickets/triage: redact, predict priority, draft a summary and reply.

The two models fail independently. Losing the foundation model never stops a
ticket from being prioritised, and losing the priority model sends the ticket
to manual triage.
"""
import base64
import json
import logging
import os
import re

import boto3
from botocore.config import Config

from app.foundation_model import OutputRejected, generate
from app.pii import redact_entities, redact_patterns

log = logging.getLogger()
log.setLevel(logging.INFO)

MAX_BODY = 4000
PRIORITIES = {"low", "medium", "high"}
_clients = {}


def client(service, read_timeout):
    # One attempt each: the total must stay under API Gateway's 30 second limit.
    key = (service, read_timeout)
    if key not in _clients:
        _clients[key] = boto3.client(service, config=Config(
            connect_timeout=1, read_timeout=read_timeout, retries={"total_max_attempts": 1}))
    return _clients[key]


def respond(status, body):
    return {"statusCode": status, "headers": {"content-type": "application/json"}, "body": json.dumps(body)}


def parse(event):
    raw = event.get("body") or ""
    if event.get("isBase64Encoded"):
        raw = base64.b64decode(raw).decode("utf-8")
    data = json.loads(raw)
    if not isinstance(data, dict):
        raise ValueError("body must be a JSON object")
    for key, limit in (("ticket_id", 40), ("subject", 200), ("body", MAX_BODY)):
        value = data.get(key)
        if not isinstance(value, str) or not value.strip() or len(value) > limit:
            raise ValueError(f"{key} must be a non-empty string of at most {limit} characters")
    if not re.fullmatch(r"[A-Z]{2,5}-\d{1,8}", data["ticket_id"]):
        raise ValueError("ticket_id must look like TCK-00001")
    return data


def predict_priority(text):
    r = client("sagemaker-runtime", 14).invoke_endpoint(
        EndpointName=os.environ["ENDPOINT_NAME"], ContentType="application/json", Body=json.dumps({"text": text}))
    result = json.loads(r["Body"].read())
    confidence = float(result["confidence"])
    if result["priority"] not in PRIORITIES or not 0 <= confidence <= 1:
        raise ValueError("unexpected prediction")
    return {"status": "ok", "value": result["priority"], "confidence": confidence,
            "needs_review": confidence < float(os.environ.get("MIN_CONFIDENCE", "0.6"))}


def draft(text, priority):
    if os.environ.get("SIMULATE_FM_FAILURE") == "true":  # demo switch, off by default
        raise TimeoutError("simulated foundation model outage")
    return generate(client("bedrock-runtime", 9), os.environ["FM_MODEL_ID"], os.environ["GUARDRAIL_ID"],
                    os.environ["GUARDRAIL_VERSION"], text, priority)


def handler(event, context):
    try:
        ticket = parse(event)
    except (ValueError, UnicodeDecodeError) as e:
        # JSON errors can echo input, so only our own messages are returned.
        ours = type(e) is ValueError
        return respond(400, {"error": str(e) if ours else "body must be valid JSON"})

    text = redact_patterns(f"{ticket['subject']} {ticket['body']}")
    pii_ok = True
    try:
        text = redact_entities(text, client("bedrock-runtime", 2),
                               os.environ["PII_GUARDRAIL_ID"], os.environ["PII_GUARDRAIL_VERSION"])
    except Exception as e:
        pii_ok = False
        log.warning(json.dumps({"event": "pii_check_failed", "error": type(e).__name__}))

    try:
        priority = predict_priority(text)
    except Exception as e:
        log.warning(json.dumps({"event": "priority_model_failed", "error": type(e).__name__}))
        priority = {"status": "unavailable", "value": None, "confidence": None, "needs_review": True}

    assistant = {"summary": None, "suggested_reply": None}
    if not pii_ok:
        # Fail closed: text that was not fully checked never leaves for the foundation model.
        assistant.update(status="skipped", message="Sensitive data check unavailable. Read the original ticket.")
    else:
        try:
            assistant.update(draft(text, priority["value"] or "unknown"), status="ok", message="Draft. Review before sending.")
        except OutputRejected as e:
            log.warning(json.dumps({"event": "fm_output_rejected", "reason": str(e)}))
            assistant.update(status="withheld", message="Draft failed safety checks. Read the original ticket.")
        except Exception as e:
            log.warning(json.dumps({"event": "fm_failed", "error": type(e).__name__}))
            assistant.update(status="unavailable", message="Summary unavailable. Read the original ticket.")

    # Statuses only. Ticket text and model output are never logged.
    log.info(json.dumps({"event": "triaged", "ticket_id": ticket["ticket_id"],
                         "priority_status": priority["status"], "assistant_status": assistant["status"]}))
    return respond(200, {
        "ticket_id": ticket["ticket_id"],
        "queue": "manual-triage" if priority["needs_review"] else f"{priority['value']}-priority",
        "priority": priority,
        "assistant": assistant,
        "redacted_text": text,
    })
