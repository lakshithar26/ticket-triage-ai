# Architecture

## Request flow

```mermaid
flowchart LR
  A[Support agent tool] -->|SigV4 signed POST| B[API Gateway<br/>IAM auth, throttling]
  B --> C[Lambda<br/>validate input, redact patterns]
  C -->|1. find names, addresses| D[Bedrock Guardrail<br/>PII masking]
  C -->|2. redacted text| E[SageMaker serverless endpoint<br/>approved model version]
  C -->|3. redacted text| F[Bedrock Guardrail<br/>+ Nova 2 Lite]
  C --> G{Output validation}
  G -->|valid| H[Priority + draft for review]
  G -->|unsafe or failed| I[Priority + safe fallback]
```

If step 1 fails, step 3 is skipped. If step 2 fails, the ticket goes to manual triage.

## Model release flow

```mermaid
flowchart LR
  subgraph Train[Training workflow]
    P[Prepare] --> T[Train] --> V[Evaluate] --> Q{Gate}
    Q -->|fail| X[Stop, nothing registered]
    Q -->|pass| R[Model Registry<br/>PendingManualApproval]
  end
  R --> M[Person reviews metrics<br/>and approves]
  subgraph Deploy[Deployment workflow]
    S[Tests] --> L[Resolve approved version] --> N[CloudFormation] --> K[Verify live version]
  end
  M --> L
  O[Older approved version] -.->|rollback| L
```

GitHub Actions signs in to AWS with short-lived OIDC credentials.
