#!/usr/bin/env bash
# Deploy an approved model version and the API.
#   scripts/deploy.sh                 newest approved version
#   scripts/deploy.sh 1               version 1 (this is also how to roll back)
#   SIMULATE_FM_FAILURE=true scripts/deploy.sh
set -euo pipefail
cd "$(dirname "$0")/.."
export PROJECT="${PROJECT:-ticket-triage}"

out() { aws cloudformation describe-stacks --stack-name "$PROJECT-bootstrap" \
  --query "Stacks[0].Outputs[?OutputKey=='$1'].OutputValue" --output text; }

MODEL_ARN="$(python -m scripts.models resolve ${1:+"$1"})"
echo "Deploying $MODEL_ARN"

rm -rf build && mkdir -p build/lambda/app
cp app/*.py build/lambda/app/

aws cloudformation package --template-file infra/app.yaml \
  --s3-bucket "$(out ArtifactBucket)" --s3-prefix lambda --output-template-file build/packaged.yaml >/dev/null
aws cloudformation deploy --template-file build/packaged.yaml --stack-name "$PROJECT-app" \
  --capabilities CAPABILITY_IAM CAPABILITY_AUTO_EXPAND --no-fail-on-empty-changeset \
  --parameter-overrides "Project=$PROJECT" "ModelPackageArn=$MODEL_ARN" \
    "SageMakerRoleArn=$(out SageMakerRoleArn)" "SimulateFmFailure=${SIMULATE_FM_FAILURE:-false}" \
    "EndpointInstanceType=${ENDPOINT_INSTANCE_TYPE:-}"

python -m scripts.verify --expected-model "$MODEL_ARN"
