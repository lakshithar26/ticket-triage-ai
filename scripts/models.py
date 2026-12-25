"""Work with the model registry.

    python -m scripts.models list
    python -m scripts.models approve <version> --reason "Metrics reviewed"
    python -m scripts.models reject  <version> --reason "..."
    python -m scripts.models resolve [version]   # ARN of an approved version, newest by default
"""
import argparse
import os
import sys

import boto3


def versions(sm, group):
    pages = sm.get_paginator("list_model_packages").paginate(
        ModelPackageGroupName=group, SortBy="CreationTime", SortOrder="Descending")
    return [m for page in pages for m in page["ModelPackageSummaryList"]]


def find(sm, group, version):
    for m in versions(sm, group):
        if m["ModelPackageVersion"] == version:
            return m
    raise SystemExit(f"Version {version} not found in {group}")


def resolve(sm, group, version=None):
    """Return an approved ARN. Unapproved versions can never be deployed."""
    if version is not None:
        m = find(sm, group, version)
        if m["ModelApprovalStatus"] != "Approved":
            raise SystemExit(f"Version {version} is {m['ModelApprovalStatus']}, not Approved")
        return m["ModelPackageArn"]
    for m in versions(sm, group):
        if m["ModelApprovalStatus"] == "Approved":
            return m["ModelPackageArn"]
    raise SystemExit("No approved model version found. Approve one first.")


def main():
    p = argparse.ArgumentParser()
    p.add_argument("command", choices=["list", "approve", "reject", "resolve"])
    p.add_argument("version", type=int, nargs="?")
    p.add_argument("--reason")
    p.add_argument("--group", default=f"{os.environ.get('PROJECT', 'ticket-triage')}-priority")
    a = p.parse_args()
    sm = boto3.client("sagemaker")
    if a.command == "list":
        for m in versions(sm, a.group):
            print(f"v{m['ModelPackageVersion']:<4}{m['ModelApprovalStatus']:<24}{m['CreationTime']:%Y-%m-%d %H:%M}")
    elif a.command == "resolve":
        print(resolve(sm, a.group, a.version))
    else:
        if a.version is None or not a.reason:
            p.error("a version and --reason are required")
        status = "Approved" if a.command == "approve" else "Rejected"
        sm.update_model_package(ModelPackageArn=find(sm, a.group, a.version)["ModelPackageArn"],
                                ModelApprovalStatus=status, ApprovalDescription=a.reason)
        print(f"Version {a.version} is now {status}")


if __name__ == "__main__":
    sys.exit(main())
