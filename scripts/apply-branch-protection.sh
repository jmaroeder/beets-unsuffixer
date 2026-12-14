#!/usr/bin/env bash
# Apply .github/rulesets/main.json to the repository and remove the legacy
# branch protection on main. Safe to re-run: the ruleset is updated in place
# if it already exists, and legacy-protection removal is skipped once gone.
# The script refuses to remove legacy protection unless the ruleset is active.
set -euo pipefail

REPO="${REPO:-jmaroeder/beets-unsuffixer}"
BRANCH="main"
RULESET_NAME="protect-main"
RULESET_FILE="$(cd "$(dirname "$0")/.." && pwd)/.github/rulesets/main.json"

if [[ "${1:-}" != "--yes" ]]; then
    read -r -p "Apply ruleset '$RULESET_NAME' and remove legacy protection on $BRANCH? [y/N] " reply
    [[ "$reply" == [yY] ]] || { echo "aborted"; exit 1; }
fi

existing_id=$(gh api "repos/$REPO/rulesets" --jq ".[] | select(.name == \"$RULESET_NAME\") | .id" || true)
if [[ -n "$existing_id" ]]; then
    gh api -X PUT "repos/$REPO/rulesets/$existing_id" --input "$RULESET_FILE" >/dev/null
    echo "updated ruleset $RULESET_NAME (id $existing_id)"
else
    new_id=$(gh api -X POST "repos/$REPO/rulesets" --input "$RULESET_FILE" --jq .id)
    echo "created ruleset $RULESET_NAME (id $new_id)"
fi

enforcement=$(gh api "repos/$REPO/rulesets" --jq ".[] | select(.name == \"$RULESET_NAME\") | .enforcement")
if [[ "$enforcement" != "active" ]]; then
    echo "ruleset $RULESET_NAME is '$enforcement'; leaving legacy protection in place" >&2
    exit 1
fi

if gh api "repos/$REPO/branches/$BRANCH/protection" >/dev/null 2>&1; then
    gh api -X DELETE "repos/$REPO/branches/$BRANCH/protection"
    echo "removed legacy branch protection on $BRANCH"
else
    echo "no legacy branch protection on $BRANCH (already removed)"
fi