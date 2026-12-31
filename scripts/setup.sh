#!/usr/bin/env bash
# Create the AWS resources. Run in AWS CloudShell:  bash scripts/setup.sh OWNER/REPO
# Safe to run again: it updates what exists and clears a failed first attempt.
set -euo pipefail
cd "$(dirname "$0")/.."
unset AWS_MAX_ATTEMPTS  # a leftover from testing would turn off retries
[[ "${1:-}" == */* ]] || { echo "Usage: bash scripts/setup.sh OWNER/REPO"; exit 1; }
owner="${1%%/*}"; repo="${1#*/}"
: "${AWS_REGION:?Run this in CloudShell, or set AWS_REGION}"
stack=$(python3 -c 'import json; print(json.load(open("config.json"))["stack_name"])')
python3 -c 'import boto3' 2>/dev/null || pip3 install --quiet --user boto3

owner_id=$(curl -fsS "https://api.github.com/users/$owner" | python3 -c 'import json,sys; print(json.load(sys.stdin)["id"])')

echo "Looking for a foundation model that can write a valid handover note ..."
found=$(python3 scripts/find_model.py) || { echo "No model is ready yet. Nothing was created."; exit 1; }
read -r provider model_region model <<<"$found"
echo "Using $model from $provider"

# An account can hold only one GitHub sign-in provider, so reuse one that this stack did not make.
oidc=$(aws iam list-open-id-connect-providers --query "OpenIDConnectProviderList[?contains(Arn,'token.actions.githubusercontent.com')].Arn" --output text)
if aws cloudformation describe-stack-resource --stack-name "$stack" --logical-resource-id GitHubOidc >/dev/null 2>&1; then oidc=""; fi

clear_failed_stack() {
  # A stack whose first creation failed cannot be updated, only removed.
  local status
  status=$(aws cloudformation describe-stacks --stack-name "$stack" --query 'Stacks[0].StackStatus' --output text 2>/dev/null || true)
  if [[ "$status" == ROLLBACK_COMPLETE ]]; then
    echo "Clearing the failed first attempt ..."
    aws cloudformation delete-stack --stack-name "$stack"
    aws cloudformation wait stack-delete-complete --stack-name "$stack"
  fi
}

deploy_stack() {  # $1: true or false, use the Bedrock guardrail
  clear_failed_stack
  aws cloudformation deploy --stack-name "$stack" --template-file infra/template.yaml \
    --capabilities CAPABILITY_IAM --no-fail-on-empty-changeset \
    --parameter-overrides GitHubOwner="$owner" GitHubOwnerId="$owner_id" GitHubRepo="$repo" UseGuardrail="$1" \
      ExistingOidcProviderArn="$oidc" ModelProvider="$provider" ModelRegion="$model_region" ModelId="$model"
}

without_guardrail() {
  echo
  echo "NOTE: AWS does not let this account use the Bedrock guardrail yet. Continuing without it."
  echo "Gemini's safety filters and the application's own checks stay on. Tell Claude about this note,"
  echo "and run setup again later to turn the guardrail on."
  deploy_stack false
}

started=$(date -u +%Y-%m-%dT%H:%M:%S)
if ! deploy_stack true; then
  failures=$(aws cloudformation describe-stack-events --stack-name "$stack" --output text \
    --query "StackEvents[?Timestamp>='$started' && contains(ResourceStatus,'FAILED')].[LogicalResourceId,ResourceStatusReason]" || true)
  echo "$failures"
  # Resources that were only cancelled because another one failed are not the cause.
  causes=$(grep -vi 'cancelled' <<<"$failures" || true)
  if [[ "$provider" == gemini ]] && grep -q '^Guardrail' <<<"$causes"; then
    without_guardrail
  else
    echo
    echo "Setup stopped. If a line above says that the account is being verified, wait and run this again."
    echo "Otherwise send Claude the lines above."
    exit 1
  fi
else
  code=0
  python3 scripts/check_guardrail.py || code=$?
  if [[ $code == 2 && "$provider" == gemini ]]; then
    without_guardrail
  elif [[ $code != 0 ]]; then
    echo "The guardrail did not behave as expected. Send Claude the lines above."
  fi
fi

role=$(aws cloudformation describe-stacks --stack-name "$stack" --query "Stacks[0].Outputs[?OutputKey=='GitHubRoleArn'].OutputValue" --output text)
cat <<END

Setup finished. Add these two repository variables in GitHub
(Settings > Secrets and variables > Actions > Variables tab):

  AWS_REGION     $AWS_REGION
  AWS_ROLE_ARN   $role
END
