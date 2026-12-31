# Technical decision note

**Use case.** Telecom support agents read each ticket, choose a team and write a handover note. A custom model picks the team. A foundation model drafts the note. A person handles anything uncertain.

**Architecture.** A TF-IDF and logistic regression model is enough for short tickets, trains in seconds and is easy to explain. A SageMaker Pipeline prepares the data, trains, evaluates and registers the model. Training runs as a SageMaker processing job because new AWS accounts start with a limit of zero training jobs. The endpoint is serverless, so it costs nothing while idle, at the price of a slow first reply. GitHub Actions signs in to AWS with short-lived tokens, so no AWS key is stored. Training and deployment are separate workflows. The note is written by Google Gemini, a managed model, because Amazon Bedrock refused every model on this new AWS account. Both sit behind one interface, so moving to Bedrock needs only a new setup run.

**Relation to the workshop.** The pipeline, registry, approval and separate deployment follow the course workshop's design, but no files were copied from it. This project has its own use case, data and three-part gate, and adds masking, reply checks and a template fallback. It has no automatic rollback on a latency alarm, which the workshop showed.

**Registration criteria.** The test set holds only wordings that the model has never seen. A model is registered only if it meets all three limits in `ml/gate.json`:

| Measure | Limit | Reason |
| --- | --- | --- |
| Macro F1 | 0.85 | Counts every team equally, so a busy team cannot hide a weak one |
| Lowest recall of any team | 0.70 | No team may lose more than 3 in 10 of its tickets |
| Gain over always choosing the busiest team | 0.40 | The model must be clearly better than a simple rule |

Version 1 scored 0.954, 0.80 (billing) and 0.888 on 350 test tickets, so it was registered. A model trained on scrambled labels was stopped by the same gate in AWS.

**Release criteria.** A registered model waits as `PendingManualApproval` until a person has read its scores. The deployment role is explicitly denied the right to approve. The deployment workflow accepts only approved versions, then checks that the live endpoint serves that exact version and routes at least 4 of 5 test tickets correctly. If not, it restores the previous version.

**Foundation model safety.** Names, phone numbers, NICs, emails, cards, accounts and addresses are replaced with placeholders before any model is called. If a pattern is still found, nothing is sent. The Bedrock guardrail runs as its own call before and after the model, so it protects any model in any region. It screens the ticket for prompt attacks and the reply for harmful content, personal data and requests for secrets. The application then checks the reply itself: exact JSON fields, lengths, no personal data, no links, no refund promises, and no number that is missing from the ticket. A reply that fails any check is never shown.

**Failure handling.** Calls have short timeouts and at most one retry. The Gemini key is kept encrypted in AWS Parameter Store. If the foundation model or the guardrail fails, or the reply is rejected, the ticket is still routed and the agent gets a template note marked for manual review. If the routing model fails or its confidence is below 0.50, the ticket goes to manual triage.

**Rollback.** Every version and its scores stay in the registry. To roll back, run the deployment workflow with the older approved version number. SageMaker prepares the old version before moving traffic to it. The same live check verifies the rollback: the endpoint's model must match the chosen package, each reply must carry the pipeline run id stored in that model, and the test tickets must pass. The result is saved in `deployment.json`.

**Limits.** The tickets are synthetic, so real accuracy would be lower. Gemini's free tier may use inputs to improve Google's products, which is acceptable only because this data is fabricated. Pattern masking can miss unusual personal details, such as another person's name. Real use would need labelled real tickets, monitoring and a privacy review.
