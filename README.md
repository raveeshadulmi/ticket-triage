# Telecom support ticket triage on AWS

Routes a customer support ticket to the right team with a custom model on Amazon SageMaker, then drafts a short handover note with a managed foundation model, Google Gemini. Amazon Bedrock works through the same interface once the AWS account may use it. Personal details are masked first, every reply is checked, and a person takes over when something is uncertain or unavailable.

- [Proposal](docs/proposal.md)
- [Technical decision note](docs/decision-note.md)
- [Supporting evidence](docs/evidence/README.md)

## Architecture

![Architecture diagram](docs/architecture.png)

Green boxes are the steps of the SageMaker Pipeline. Diagram source: [docs/architecture.mmd](docs/architecture.mmd)

| Folder | Contents |
| --- | --- |
| `ml/` | Masking, data preparation, training, evaluation, serving code and gate limits |
| `pipeline/` | SageMaker pipeline definition, the script that runs it, and the local gate test |
| `deploy/` | Deployment and rollback |
| `app/` | The triage application, output checks and the authentication check |
| `infra/` | CloudFormation template: storage, roles, model registry, guardrail |
| `scripts/` | Data generator, setup, approval and clean-up |
| `data/` | Synthetic tickets. Every name, number and address is made up |
| `.github/workflows/` | Tests, training pipeline, and deployment |

## Run it

You need an AWS account and this repository on GitHub. No AWS key is stored anywhere.

**1. Create the AWS resources.** Upload the repository to AWS CloudShell, then:

```bash
bash scripts/setup.sh OWNER/REPO
```

The script is safe to run again. It tests which foundation model answers. If Bedrock does not, it asks for a Gemini API key, which is stored encrypted in AWS Parameter Store and never in this repository.

**2. Publish to GitHub.** Run `bash scripts/publish.sh OWNER/REPO`. It signs in through the browser, pushes the code, and sets the two repository variables that the workflows need, `AWS_REGION` and `AWS_ROLE_ARN`. Neither is a secret. Run it again later to add the collected evidence.

**3. Train.** In the Actions tab, run **1 - Train and register model**. The `bad-model` mode shows the gate stopping a bad model in the cloud. The `retry` mode continues a failed normal run from the step that failed.

**4. Approve.** In CloudShell:

```bash
python3 scripts/approve.py        # list versions
python3 scripts/approve.py 1      # read the scores, then approve
```

**5. Deploy.** In the Actions tab, run **2 - Deploy approved model**.

**6. Use it.** In CloudShell:

```bash
python3 app/auth_check.py                          # unsigned refused, signed accepted
python3 app/triage.py D1                           # normal ticket
python3 app/triage.py D1 --simulate model-down   # dependency failure
python3 app/triage.py D1 --simulate unsafe-output  # unsafe reply blocked
python3 app/triage.py --list                       # other tickets
```

**7. Clean up.**

```bash
python3 scripts/cleanup.py
```

## Roll back

Run **2 - Deploy approved model** with the number of an older approved version. The workflow verifies that this version is live. See the decision note.

## Test without AWS

Uses Python 3.10.

```bash
pip install -r requirements-dev.txt
pytest -q
python pipeline/local_gate_test.py
```

The gate test trains a good model and a deliberately bad one, then applies the real pipeline's quality gate to both.

## How the failures are simulated

- `model-down` points the foundation model call at an address where nothing answers, so a real connection error is handled.
- `unsafe-output` replaces the model's reply with a fixed unsafe one, then runs the real guardrail and the real checks on it.
- `bad-model` scrambles 90% of the training labels.

## Reused code and contributions

- The overall design follows the course workshop, which classified short customer complaints. The shared parts are an n-gram and logistic regression model, a SageMaker pipeline with an evaluation gate, a model registry with manual approval, a separate GitHub Actions deployment that signs in with OIDC, and Bedrock guardrails.
- No files were copied from the workshop repositories. These parts differ from the workshop:
  - The use case is telecom support tickets for five teams, with its own synthetic data. Testing uses only wordings that the model has not seen.
  - The gate checks three measures instead of one, and a local test proves that it rejects a bad model.
  - The model uses the ready-made AWS scikit-learn container and a serverless endpoint instead of custom Docker images.
  - The foundation model writes a handover note for the chosen team. Personal details are masked first, the application checks every reply, and a template note takes over when the model fails.
  - Rollback means deploying an older approved version again. The workshop rolled back automatically on a latency alarm, which this project does not have.
- Services and libraries: Amazon SageMaker with the AWS scikit-learn container, Amazon Bedrock, Google Gemini, boto3, scikit-learn, pandas, and the public GitHub Actions named in the workflow files.
- The code, documents and synthetic data were written with the help of an AI assistant (Claude).
- My own contribution: I chose the telecom ticket use case, set up AWS and GitHub, ran the training and deployment, reviewed the scores before approving the model, and tested the failure cases.
