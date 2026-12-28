# Support Ticket Triage

Prototype for the Applied AI Deployment assessment. Support agents send a ticket to one authenticated API and get back:

1. a priority from a custom scikit-learn model on Amazon SageMaker, used to pick the queue
2. a draft summary and reply from Amazon Nova 2 Lite on Amazon Bedrock, for an agent to review

If the foundation model fails, the ticket is still prioritised. If the priority model fails, the ticket goes to manual triage.

[Architecture](docs/architecture.md) | [Decision note](docs/decision-note.md) | [Evidence](docs/evidence.md)

## Layout

| Path | Purpose |
|---|---|
| `data/` | Synthetic ticket generator and its output |
| `ml/` | Prepare, train, evaluate and serve |
| `config/gate.json` | Release thresholds, used locally and in the cloud |
| `pipeline/` | SageMaker Pipeline definition and runner |
| `app/` | Lambda: PII redaction, both model calls, output validation |
| `infra/` | CloudFormation: `bootstrap.yaml` (once), `app.yaml` (each deployment) |
| `scripts/` | Local gate test, registry, deploy, verify, invoke, cleanup |
| `.github/workflows/` | `ci.yml`, `train.yml`, `deploy.yml` |

## Run locally (no AWS account)

Needs Python 3.10 to 3.13.

```bash
python -m venv .venv && source .venv/bin/activate
pip install -r requirements-dev.txt
pytest -q
python scripts/local_pipeline.py                   # gate passes, exit code 0
python scripts/local_pipeline.py --corrupt-labels  # gate blocks the model, exit code 1
```

## Set up AWS (once)

Needs AWS CLI v2 and permission to create IAM roles. Use a region that offers Bedrock Guardrails, SageMaker
serverless inference and the Nova 2 Lite inference profile. `us-east-1` is the default choice.

1. Create the GitHub repository and push this code to `main`.
2. Find the repository's OIDC subject prefix. Repositories created after 15 July 2026 include numeric IDs.

   ```bash
   gh api /repos/OWNER/REPO/actions/oidc/customization/sub --jq .sub_claim_prefix
   # e.g. repo:OWNER@123/REPO@456   (older repositories: repo:OWNER/REPO)
   ```

3. Create the shared resources. If the account already has the GitHub OIDC provider, also pass
   `ExistingOidcProviderArn=<arn>`.

   ```bash
   export AWS_DEFAULT_REGION=us-east-1
   aws cloudformation deploy --stack-name ticket-triage-bootstrap \
     --template-file infra/bootstrap.yaml --capabilities CAPABILITY_NAMED_IAM \
     --parameter-overrides "GitHubSubPrefix=repo:OWNER@123/REPO@456"
   aws cloudformation describe-stacks --stack-name ticket-triage-bootstrap --query "Stacks[0].Outputs"
   ```

4. In GitHub, under Settings > Secrets and variables > Actions > Variables, add `AWS_ROLE_ARN` (the `GitHubRoleArn`
   output) and `AWS_REGION`. No AWS keys are stored.

### Compute

Preparation and evaluation run on `ml.t3.medium`, and training runs on `ml.t3.large`. Before the first run, open Service Quotas >
Amazon SageMaker and check that these are at least 1: `ml.t3.large for training job usage` and
`ml.t3.medium for processing job usage`.

The endpoint is serverless by default, so it has no instance type and no idle cost. To host it on an instance
instead, check `ml.t2.medium for endpoint usage`, then set `ENDPOINT_INSTANCE_TYPE=ml.t2.medium` before the first deployment,
as a shell variable or a GitHub repository variable. Keep the setting the same for later deployments. This endpoint bills
until you run the cleanup script. T3 is not offered here because the CloudFormation rules for endpoints do not list it.

## Train, approve, deploy

| Step | GitHub Actions | Command line |
|---|---|---|
| Train and register | **Train and register model** | `python -m pipeline.run` |
| Review and approve | - | `python -m scripts.models list`, then `python -m scripts.models approve 1 --reason "Metrics reviewed"` |
| Deploy and verify | **Deploy approved model** | `scripts/deploy.sh` |

Pushing the code may already have started a training run. Runs started before step 4 fail and can be re-run.

## Call the API

```bash
python -m scripts.invoke events/ticket_with_pii.json              # signed: 200
python -m scripts.invoke events/ticket_with_pii.json --unsigned   # 403
python -m scripts.invoke events/ticket_prompt_injection.json
```

The first call after a quiet period can be slow while the serverless endpoint starts. It may return `manual-triage`.
Send it again.

## Failure and rollback demos

```bash
SIMULATE_FM_FAILURE=true scripts/deploy.sh   # assistant.status is "unavailable", priority still works
scripts/deploy.sh                            # back to normal
python -m pipeline.run --corrupt-labels      # the cloud gate rejects a bad model
scripts/deploy.sh 1                          # roll back to approved version 1, then verify
```

## Clean up

```bash
scripts/cleanup.sh
```

## Limitations

- Tickets come from templates, so scores are higher than real tickets would give.
- PII detection and output checks are for English.
- Output checks use patterns and cannot catch every wrong statement, so an agent must review each draft.

## Attribution

Edit this section so that it is accurate before you submit.

- Workshop: the initial code was written without the workshop repositories and no files were copied from them. They were
  then used as a reference, which led to one added log permission in `infra/bootstrap.yaml`.
  - https://github.com/rav94/sagemaker-ai-signal-to-action-workshop
  - https://github.com/rav94/ai-signal-insight-action-workshop
- AI assistance: the initial code and documents were generated with Claude (Anthropic).
- My contributions: _list what you designed, changed, deployed and tested._
- Libraries: scikit-learn, pandas, boto3, SageMaker Python SDK v2, pytest, moto, cfn-lint.
