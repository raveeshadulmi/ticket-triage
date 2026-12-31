# Supporting evidence

Each row needs a file or link from a real run. Rows marked "to add" have not been captured yet.

| Rubric item | Evidence | Status |
| --- | --- | --- |
| Automated cloud ML pipeline | Screenshot or `pipeline-normal.json` from the "1 - Train and register model" run | to add |
| Registration gate and failure test | Output of `python pipeline/local_gate_test.py`, in the "Tests" workflow | [Tests run](https://github.com/raveeshadulmi/ticket-triage/actions/runs/52902660772) |
| Gate in the cloud (extra) | `pipeline-bad-model.json` from a run in `bad-model` mode | to add |
| Registry, versioning and approval | Screenshot of `python3 scripts/approve.py` before and after approval | to add |
| Separate CI/CD deployment | Link to the "2 - Deploy approved model" run and `deployment.json` | to add |
| Authenticated inference | `authentication.json` | to add |
| Rollback | Decision note, section Rollback | written |
| Foundation model and output validation | `triage-D1-normal.json` | to add |
| Personal data protection | Steps 1 and 2 of the same run | to add |
| Unsafe output blocked | `triage-D1-unsafe-output.json` | to add |
| Dependency failure | `triage-D1-model-down.json` | to add |
| Clean-up | Screenshot of `python3 scripts/cleanup.py` | to add |
| Demonstration video | Link | to add |
