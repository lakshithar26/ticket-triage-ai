#!/usr/bin/env bash
# Delete everything this project created. Capture your evidence first.
set -euo pipefail
export PROJECT="${PROJECT:-ticket-triage}"
ACCOUNT="$(aws sts get-caller-identity --query Account --output text)"
REGION="$(aws configure get region || true)"; REGION="${AWS_REGION:-${AWS_DEFAULT_REGION:-$REGION}}"
BUCKET="$PROJECT-$ACCOUNT-$REGION"
read -rp "Permanently delete $PROJECT stacks, models and s3://$BUCKET in $ACCOUNT/$REGION? Type the project name: " answer
[[ "$answer" == "$PROJECT" ]] || { echo "Cancelled"; exit 1; }

aws cloudformation delete-stack --stack-name "$PROJECT-app"
aws cloudformation wait stack-delete-complete --stack-name "$PROJECT-app"
aws sagemaker delete-pipeline --pipeline-name "$PROJECT-training" >/dev/null || true
for arn in $(aws sagemaker list-model-packages --model-package-group-name "$PROJECT-priority" \
    --query "ModelPackageSummaryList[].ModelPackageArn" --output text); do
  aws sagemaker delete-model-package --model-package-name "$arn"
done
aws sagemaker delete-model-package-group --model-package-group-name "$PROJECT-priority"
python - "$BUCKET" <<'PY'
import sys, boto3
bucket = boto3.resource("s3").Bucket(sys.argv[1])
bucket.object_versions.delete()
bucket.delete()
PY
aws cloudformation delete-stack --stack-name "$PROJECT-bootstrap"
aws cloudformation wait stack-delete-complete --stack-name "$PROJECT-bootstrap"
echo "Done. SageMaker job logs may remain in CloudWatch under /aws/sagemaker/."
