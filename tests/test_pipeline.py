import json

import boto3
import pytest
from moto import mock_aws

BUCKET, ROLE = "test-bucket", "arn:aws:iam::123456789012:role/test"


@pytest.fixture
def definition(monkeypatch):
    for k in ("AWS_ACCESS_KEY_ID", "AWS_SECRET_ACCESS_KEY"):
        monkeypatch.setenv(k, "testing")
    monkeypatch.setenv("AWS_DEFAULT_REGION", "us-east-1")
    with mock_aws():
        from sagemaker.workflow.pipeline_context import PipelineSession

        from pipeline.pipeline import build_pipeline
        session = boto3.Session(region_name="us-east-1")
        session.client("s3").create_bucket(Bucket=BUCKET)
        ps = PipelineSession(boto_session=session, default_bucket=BUCKET)
        yield json.loads(build_pipeline(ps, ROLE, BUCKET, "ticket-triage").definition())


def test_registration_only_happens_behind_the_gate(definition):
    steps = {s["Name"]: s for s in definition["Steps"]}
    assert list(steps) == ["PrepareData", "TrainModel", "EvaluateModel", "EvaluationGate"]
    gate = steps["EvaluationGate"]["Arguments"]
    assert gate["Conditions"][0]["LeftValue"]["Std:JsonGet"]["Path"] == "gate.passed"
    assert [s["Type"] for s in gate["ElseSteps"]] == ["Fail"]
    register = gate["IfSteps"]
    assert [s["Type"] for s in register] == ["RegisterModel"]
    assert register[0]["Arguments"]["ModelApprovalStatus"] == "PendingManualApproval"


def test_jobs_use_t3_medium(definition):
    text = json.dumps(definition)
    assert text.count('"InstanceType": "ml.t3.medium"') == 3 and "ml.m5" not in text


def test_only_approved_versions_can_be_resolved():
    from scripts.models import resolve

    class SM:
        def get_paginator(self, _):
            return self

        def paginate(self, **_):
            return [{"ModelPackageSummaryList": [
                {"ModelPackageVersion": v, "ModelApprovalStatus": s, "ModelPackageArn": f"arn/{v}"}
                for v, s in ((3, "PendingManualApproval"), (2, "Approved"), (1, "Approved"))]}]
    assert resolve(SM(), "g") == "arn/2"
    assert resolve(SM(), "g", 1) == "arn/1"
    with pytest.raises(SystemExit):
        resolve(SM(), "g", 3)
