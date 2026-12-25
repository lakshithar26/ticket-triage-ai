"""Send a SigV4-signed request with your AWS credentials.

    python -m scripts.invoke events/ticket_with_pii.json
    python -m scripts.invoke events/ticket_with_pii.json --unsigned   # expect 403
"""
import argparse
import json
import os
import urllib.error
import urllib.request

import boto3
from botocore.auth import SigV4Auth
from botocore.awsrequest import AWSRequest

from scripts.common import stack_outputs


def call(url, payload, signed=True):
    body = json.dumps(payload).encode()
    headers = {"content-type": "application/json"}
    if signed:
        session = boto3.Session()
        request = AWSRequest("POST", url, data=body, headers=headers)
        SigV4Auth(session.get_credentials().get_frozen_credentials(), "execute-api", session.region_name).add_auth(request)
        headers = dict(request.headers)
    try:
        with urllib.request.urlopen(urllib.request.Request(url, body, headers, method="POST"), timeout=35) as r:
            return r.status, json.loads(r.read())
    except urllib.error.HTTPError as e:
        return e.code, e.read().decode()


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("event")
    p.add_argument("--unsigned", action="store_true")
    a = p.parse_args()
    url = stack_outputs(f"{os.environ.get('PROJECT', 'ticket-triage')}-app")["ApiUrl"]
    with open(a.event) as f:
        status, result = call(url, json.load(f), signed=not a.unsigned)
    print("HTTP", status)
    print(json.dumps(result, indent=2))
