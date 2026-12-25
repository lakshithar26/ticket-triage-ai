# Technical Decision Note

**Use case.** Support agents lose time sorting tickets and reading long messages. A custom model predicts priority and
selects a queue. A foundation model drafts a summary and reply. An agent reviews every draft.

**Architecture.** AWS provides the registry, serverless inference and guardrails in one platform. Serverless inference
suits low, irregular traffic and has no idle instance cost, but the first call can be slow. TF-IDF with logistic regression
is quick to train and is enough for this scope. One Lambda function applies the same controls to every request. Training
and deployment are separate workflows, so a new model never goes live just because training finished.

**Registration and release.** Missing an urgent ticket costs more than over-prioritising a minor one, so accuracy alone
is not enough. All four checks must pass on held-out data:

| Check | Limit | Reason |
|---|---|---|
| Macro F1 | at least 0.80 | All priorities count equally |
| Recall on high | at least 0.85 | Urgent tickets must be found |
| High predicted as low | at most 2% | The most harmful error |
| Macro F1 gain over majority baseline | at least 0.30 | The model must add value |

A passing model is registered as `PendingManualApproval`. A person reviews it, and only `Approved` versions can be
deployed. The limits are starting points for synthetic data and need review against real tickets.

**Foundation model safety.** Local patterns remove emails, phones, cards, national IDs and secrets, then a masking
guardrail finds names and addresses. A second guardrail blocks prompt attacks, harmful content and remaining PII. The application then
checks the JSON fields and lengths, and rejects PII, links, markup, refund promises, credential requests and numbers that
are not in the ticket. Rejected text is never returned, and ticket text is never logged.

**Failure handling.** Calls have short timeouts and no retries, to stay within the API's 30-second limit.

| Failure | Result |
|---|---|
| Foundation model down | Priority still returned, summary marked unavailable |
| Unsafe or invalid draft | Draft withheld |
| PII check down | Foundation model skipped |
| Priority model down or unsure | Manual triage |

**Rollback.** Trigger: failed verification, or agents correcting many more priorities than usual. Run the deployment
workflow with the previous approved version number. CloudFormation creates a model and endpoint configuration from that
registry version and updates the same endpoint, so the API address does not change. Verification follows the endpoint to
its registry ARN, compares it with the expected one, and checks that a signed request succeeds and an unsigned one is
refused. The faulty version is then marked `Rejected` so that it cannot be deployed again.
