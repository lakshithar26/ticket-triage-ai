# Evidence

Replace each _TODO_ with a link or screenshot. Hide account IDs if the repository is public.

| Criterion | Marks | Capture | Link |
|---|---|---|---|
| Automated cloud ML pipeline | 10 | Successful SageMaker pipeline graph and training workflow run | _TODO_ |
| Registration gate and failure test | 10 | CI steps for the good and bad model, `gate-evidence` artifact | _TODO_ |
| Registry, versioning and approval | 10 | Two versions with metrics, approval status and reason | _TODO_ |
| Separate CI/CD deployment | 10 | Deployment workflow run | _TODO_ |
| Authenticated inference | 7 | 200 signed, 403 unsigned, output of `verify.py` | _TODO_ |
| Rollback | 3 | [Decision note](decision-note.md) | done |
| FM integration | 10 | Response with `assistant.status` = `ok` | _TODO_ |
| Output validation | 8 | `test_unsafe_output_never_reaches_the_user` in the CI log | _TODO_ |
| PII handling | 8 | `redacted_text` in the response | _TODO_ |
| Guardrails | 8 | Prompt injection response, guardrail settings in the console | _TODO_ |
| Dependency failure | 6 | Response with `assistant.status` = `unavailable` and a priority | _TODO_ |

## Demo plan (under 5 minutes)

| Time | Show |
|---|---|
| 0:00 | Use case and architecture diagram |
| 0:40 | Pipeline graph, approved version in the registry |
| 1:30 | Unsigned call refused, signed call succeeds |
| 2:20 | Redacted text, summary and reply |
| 3:10 | Simulated foundation model outage: priority still returned |
| 4:00 | Bad model blocked by the gate |

Before recording, send one request to wake the endpoint. Deploying the simulated outage takes a few minutes, so record
that part separately or deploy it in advance.
