# Supporting evidence

Everything here comes from real runs on 31 December 2026. The AWS account number is removed from the files, and the screenshots are cropped so that it does not show.

| Rubric item | Evidence | File or link |
| --- | --- | --- |
| Automated cloud ML pipeline | `pipeline-normal.json` lists every step of the run that registered version 1 | [pipeline-normal.json](pipeline-normal.json) |
| Training runs | Screenshot of the three runs | [training-runs.png](training-runs.png) |
| Registration gate and failure test | Output of `python pipeline/local_gate_test.py`, in the "Tests" workflow | [Tests run](https://github.com/raveeshadulmi/ticket-triage/actions/runs/52905741625) |
| Gate in the cloud (extra) | `pipeline-bad-model.json` shows that the gate stopped a deliberately bad model | [pipeline-bad-model.json](pipeline-bad-model.json) |
| Gate in the cloud (extra) | Screenshot of the same run | [gate-blocked-bad-model.png](gate-blocked-bad-model.png) |
| Registry, versioning and approval | Version 1 before and after approval, with its scores and the reason | [model-approved.png](model-approved.png) |
| Separate CI/CD deployment | `deployment.json` from the "2 - Deploy approved model" run | [deployment.json](deployment.json) |
| Separate CI/CD deployment | Screenshot of the same run | [deployment-verified.png](deployment-verified.png) |
| Authenticated inference | `authentication.json` shows an unsigned request refused and a signed one answered | [authentication.json](authentication.json) |
| Rollback | Method and checks. It was not needed, so it has not been run | [Decision note](../decision-note.md) |
| Foundation model and output validation | `triage-D1-normal.json` | [triage-D1-normal.json](triage-D1-normal.json) |
| Personal data protection | `sent_to_models` and `masked` in `triage-D1-normal.json` show what the models received | [triage-D1-normal.json](triage-D1-normal.json) |
| Unsafe output blocked | `triage-D1-unsafe-output.json` | [triage-D1-unsafe-output.json](triage-D1-unsafe-output.json) |
| Dependency failure | `triage-D1-model-down.json` | [triage-D1-model-down.json](triage-D1-model-down.json) |
| Clean-up | `scripts/cleanup.py` removes everything from AWS | [cleanup.py](../../scripts/cleanup.py) |

## Results of the released model

Version 1 was tested on 350 tickets whose wordings it had never seen.

| Measure | Limit | Result |
| --- | --- | --- |
| Macro F1 | 0.85 | 0.954 |
| Lowest recall of any team (billing) | 0.70 | 0.800 |
| Gain over always choosing the busiest team | 0.40 | 0.888 |

The first training run passed the gate but stopped at the registration step, because the pipeline role lacked one permission. After the permission was added, the same run continued from that step and registered version 1.
