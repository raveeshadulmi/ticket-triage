#!/usr/bin/env bash
# Put the project on GitHub from AWS CloudShell, with any evidence collected so far.
#   bash scripts/publish.sh OWNER/REPO
# Run it again at any time to send new changes. You sign in through your browser,
# so no password or token is typed or pasted here.
set -euo pipefail
[[ "${1:-}" == */* ]] || { echo "Usage: bash publish.sh OWNER/REPO"; exit 1; }
target="$1"
project="${PROJECT_DIR:-$HOME/ticket-triage}"
self="$(cd "$(dirname "$0")" && pwd)/$(basename "$0")"
cd "$project"
[[ "$self" -ef scripts/publish.sh ]] || cp "$self" scripts/publish.sh

# 1. GitHub's own command-line tool, checked against its published checksum.
export PATH="$HOME/.local/bin:$PATH"
if ! command -v gh >/dev/null; then
  echo "Installing the GitHub command-line tool ..."
  version=$(curl -fsSLI -o /dev/null -w '%{url_effective}' https://github.com/cli/cli/releases/latest | sed 's|.*/v||')
  case "$(uname -m)" in aarch64|arm64) arch=arm64 ;; *) arch=amd64 ;; esac
  name="gh_${version}_linux_${arch}"
  work=$(mktemp -d)
  (
    cd "$work"
    base="https://github.com/cli/cli/releases/download/v$version"
    curl -fsSLO "$base/$name.tar.gz"
    curl -fsSL "$base/gh_${version}_checksums.txt" | grep " $name.tar.gz\$" | sha256sum -c --quiet -
    tar -xzf "$name.tar.gz"
  )
  mkdir -p "$HOME/.local/bin"
  cp "$work/$name/bin/gh" "$HOME/.local/bin/gh"
fi

# 2. Sign in. The "workflow" permission is needed to upload .github/workflows.
if ! gh auth status --hostname github.com >/dev/null 2>&1; then
  echo
  echo "Copy the code shown below, press Enter, then open https://github.com/login/device"
  echo "in your browser and type the code there. Ignore any message about opening a browser."
  gh auth login --hostname github.com --git-protocol https --web --scopes workflow
fi
gh auth setup-git
login=$(gh api user --jq .login)
echo "Signed in to GitHub as $login"

if ! gh repo view "$target" >/dev/null 2>&1; then
  if [[ "${target%%/*}" != "$login" ]]; then
    echo "$login cannot open $target. Sign out with 'gh auth logout' and use the right account."
    exit 1
  fi
  echo "Creating the private repository $target"
  gh repo create "$target" --private
fi

# 3. The two values that GitHub Actions needs to reach AWS. They are not secrets.
stack=$(python3 -c 'import json; print(json.load(open("config.json"))["stack_name"])')
role=$(aws cloudformation describe-stacks --stack-name "$stack" --output text \
  --query "Stacks[0].Outputs[?OutputKey=='GitHubRoleArn'].OutputValue" 2>/dev/null || true)
if [[ "$role" == arn:* ]]; then
  gh variable set AWS_REGION --repo "$target" --body "$AWS_REGION"
  gh variable set AWS_ROLE_ARN --repo "$target" --body "$role"
else
  echo "Setup has not finished yet, so the AWS values were not set. Run this again after setup."
fi

# 4. Collect evidence from finished workflow runs and from this machine.
downloads=$(mktemp -d)
for workflow in train.yml deploy.yml; do
  for run in $(gh run list --repo "$target" --workflow "$workflow" --status success --limit 5 \
      --json databaseId --jq 'reverse | .[].databaseId' 2>/dev/null || true); do
    gh run download "$run" --repo "$target" --dir "$downloads/$run" 2>/dev/null || true
    find "$downloads/$run" -name '*.json' -exec cp {} "$downloads/" \; 2>/dev/null || true
  done
done
tests=$(gh run list --repo "$target" --workflow tests.yml --status success --limit 1 --json url --jq '.[0].url // ""' 2>/dev/null || true)
TESTS_URL="$tests" python3 - "$downloads" build/evidence <<'PY'
import os, pathlib, re, sys
out = pathlib.Path("docs/evidence")
for folder in map(pathlib.Path, sys.argv[1:]):
    for f in sorted(folder.glob("*.json")) if folder.is_dir() else []:
        # Hide the 12-digit AWS account number.
        (out / f.name).write_text(re.sub(r"(?<!\d)\d{12}(?!\d)", "<account>", f.read_text()))
page = out / "README.md"
lines = page.read_text().splitlines()
for i, line in enumerate(lines):
    names = [n for n in re.findall(r"`([\w-]+\.json)`", line) if (out / n).exists()]
    if names and line.endswith("| to add |"):
        lines[i] = line[:-len("to add |")] + ", ".join("[%s](%s)" % (n, n) for n in names) + " |"
    if "local_gate_test" in line and line.endswith("| to add |") and os.environ["TESTS_URL"]:
        lines[i] = line[:-len("to add |")] + "[Tests run](%s) |" % os.environ["TESTS_URL"]
page.write_text("\n".join(lines) + "\n")
PY

# 5. Commit and push. Nothing on GitHub is ever overwritten by force.
url="${GIT_URL:-https://github.com/$target.git}"
[[ -d .git ]] || git init -q -b main
git remote get-url origin >/dev/null 2>&1 || git remote add origin "$url"
git remote set-url origin "$url"
git config user.name "$login"
git config user.email "$(gh api user --jq '"\(.id)+\(.login)@users.noreply.github.com"')"
git fetch -q origin
if git rev-parse -q --verify origin/main >/dev/null && ! git rev-parse -q --verify HEAD >/dev/null; then
  git reset -q origin/main  # keep what is already on GitHub as the starting point
fi
git add -A
git diff --cached --quiet || git commit -qm "${MESSAGE:-Update ticket triage project and evidence}"
if git rev-parse -q --verify origin/main >/dev/null; then git pull -q --rebase origin main; fi
git push -q -u origin HEAD:main
echo
echo "Done. Open https://github.com/$target/actions"
