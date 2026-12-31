# Proposal

This project supports first-line support agents at a telecom company, who read each customer ticket, choose the team that should fix it, and write a handover note. A custom machine learning model, deployed on Amazon SageMaker, will predict the right team (billing, network, broadband, SIM and account, or device support). A managed foundation model on Amazon Bedrock will then write a short handover summary for that team, after personal details have been masked. All tickets are synthetic, with fabricated names, phone numbers and ID numbers, and the platform is AWS. The main failure scenario is Amazon Bedrock being unavailable: agents would lose the automatic summary, which slows handovers, so the system will still route the ticket and show a basic template summary marked for manual review.

## Change since the proposal

Amazon Bedrock refused every model on the new AWS account, so Google Gemini writes the summary instead. The workflow, the safety checks and the failure scenario are the same: if the foundation model is unavailable, the ticket is still routed and the agent gets a template summary marked for manual review.
