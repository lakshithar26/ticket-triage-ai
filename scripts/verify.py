"""Post-deployment checks. Also proves which model version is live after a rollback."""
import argparse
import json
import os
import sys

import boto3

from scripts.common import stack_outputs
from scripts.invoke import call


def live_model(sm, endpoint):
    """Follow the endpoint to the registry version it is really serving."""
    e = sm.describe_endpoint(EndpointName=endpoint)
    config = sm.describe_endpoint_config(EndpointConfigName=e["EndpointConfigName"])
    model = sm.describe_model(ModelName=config["ProductionVariants"][0]["ModelName"])
    container = (model.get("Containers") or [model.get("PrimaryContainer")])[0]
    return e["EndpointStatus"], container.get("ModelPackageName")


def main():
    p = argparse.ArgumentParser()
    p.add_argument("--expected-model", required=True)
    a = p.parse_args()
    out = stack_outputs(f"{os.environ.get('PROJECT', 'ticket-triage')}-app")
    with open("events/ticket_with_pii.json") as f:
        ticket = json.load(f)

    status, arn = live_model(boto3.client("sagemaker"), out["EndpointName"])
    unsigned, _ = call(out["ApiUrl"], ticket, signed=False)
    for _ in range(3):  # a serverless endpoint can be slow on its first request
        code, body = call(out["ApiUrl"], ticket)
        if code == 200 and body["priority"]["status"] == "ok":
            break
    ok = code == 200
    checks = {
        "endpoint is InService": status == "InService",
        "live model is the expected version": arn == a.expected_model,
        "unsigned request is refused": unsigned == 403,
        "signed request succeeds": ok,
        "priority is predicted": ok and body["priority"]["status"] == "ok",
        "PII is removed": ok and "nimal.perera@example.com" not in json.dumps(body),
    }
    for name, passed in checks.items():
        print("PASS" if passed else "FAIL", name)
    print("Live model:", arn)
    if ok:
        # Reported, not enforced: a foundation model outage must not block a model rollback.
        print("Assistant status:", body["assistant"]["status"])
    return 0 if all(checks.values()) else 1


if __name__ == "__main__":
    sys.exit(main())
