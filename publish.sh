#!/usr/bin/env bash
# Push this folder to github.com/mict0/mict0. Safe to run as often as you like.
# Usage:  ./publish.sh "optional commit message"
set -euo pipefail
cd "$(dirname "$0")"
REMOTE="${PROFILE_REMOTE:-https://github.com/mict0/mict0.git}"
MSG="${1:-Update profile}"

if [ ! -d .git ]; then
  echo "First run: linking this folder to $REMOTE"
  git init -q -b main
  git remote add origin "$REMOTE"
  # Adopt the repo's existing history (e.g. files uploaded through the browser)
  if git fetch -q origin main 2>/dev/null; then git reset -q --soft origin/main; fi
fi

git add -A
git diff --cached --quiet || git commit -q -m "$MSG"

# The daily workflow commits refreshed cards; replay your changes on top (yours win on conflict)
if git fetch -q origin main 2>/dev/null; then
  git rebase -q -X theirs origin/main
fi

if [ "$(git rev-parse HEAD)" = "$(git rev-parse origin/main 2>/dev/null || echo none)" ]; then
  echo "Nothing new to push."
else
  git push -q -u origin main
  echo "Pushed. The Refresh profile workflow rebuilds your cards in about a minute."
fi
