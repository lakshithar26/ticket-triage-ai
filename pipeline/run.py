"""Upload inputs, create or update the pipeline, start it and wait for the result."""
import argparse
import os
import pathlib
import sys
import time

import boto3
from sagemaker.workflow.pipeline_context import PipelineSession

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1]))
from pipeline.pipeline import build_pipeline  # noqa: E402
from scripts.common import stack_outputs  # noqa: E402


def main():
    p = argparse.ArgumentParser()
    p.add_argument("--project", default=os.environ.get("PROJECT", "ticket-triage"))
    p.add_argument("--corrupt-labels", action="store_true", help="prove that the cloud gate blocks a bad model")
    a = p.parse_args()

    out = stack_outputs(f"{a.project}-bootstrap")
    bucket, role = out["ArtifactBucket"], out["SageMakerRoleArn"]
    s3 = boto3.client("s3")
    s3.upload_file("data/tickets.csv", bucket, "data/tickets.csv")
    s3.upload_file("config/gate.json", bucket, "config/gate.json")

    session = PipelineSession(default_bucket=bucket)
    pipe = build_pipeline(session, role, bucket, a.project, os.environ.get("GITHUB_SHA", "local"))
    pipe.upsert(role_arn=role)
    execution = pipe.start(parameters={"CorruptLabels": str(a.corrupt_labels).lower()})
    print("Started", execution.arn, flush=True)

    sm = boto3.client("sagemaker")
    while True:
        d = sm.describe_pipeline_execution(PipelineExecutionArn=execution.arn)
        if d["PipelineExecutionStatus"] not in ("Executing", "Stopping"):
            break
        time.sleep(30)
    for s in sm.list_pipeline_execution_steps(
            PipelineExecutionArn=execution.arn, SortOrder="Ascending")["PipelineExecutionSteps"]:
        print(f"{s['StepName']:<32}{s['StepStatus']:<12}{s.get('FailureReason', '')}")
    print("Pipeline:", d["PipelineExecutionStatus"])
    return 0 if d["PipelineExecutionStatus"] == "Succeeded" else 1


if __name__ == "__main__":
    sys.exit(main())
