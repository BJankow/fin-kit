#!/usr/bin/env bash
# Fills a fresh Windmill: your password, the workspace fin-kit and the agents and jobs kept in
# git. Once the workspace is complete it changes nothing, so it never undoes an edit made in
# Windmill.
set -euo pipefail

source /setup/login.sh
UNFINISHED="fin-kit (setup not finished)"

PASSWORD="$(cat /run/secrets/admin_password)"
if ! TOKEN="$(login "$PASSWORD")"; then
    # Windmill's own default, the same in every new installation
    TOKEN="$(login changeme)" || { echo "Neither data/secrets/admin_password nor the default password works" >&2; exit 1; }
    jq -n --arg password "$PASSWORD" '$ARGS.named' | call --json @- "$API/users/setpassword" >/dev/null
    echo "Password of $EMAIL set"
fi

NAME="$(call "$API/workspaces/list" | jq -r '.[] | select(.id == "fin-kit") | .name')"
if [[ -n "$NAME" && "$NAME" != "$UNFINISHED" ]]; then
    echo "Workspace fin-kit is already there, left as it is"
    exit 0
fi
if [[ -z "$NAME" ]]; then
    jq -n --arg name "$UNFINISHED" '{id: "fin-kit", name: $name}' | call --json @- "$API/workspaces/create" >/dev/null
fi

# the forms for providers and databases; they go to Windmill's own workspace, shared by all others
wmill hub pull --base-url "$URL" --workspace admins --token "$TOKEN" >/dev/null

cp -r /workspace /tmp/workspace
cd /tmp/workspace
wmill sync push --yes --base-url "$URL" --workspace fin-kit --token "$TOKEN"

if [[ "$(call "$API/w/fin-kit/variables/exists/f/jobs/results_password")" == false ]]; then
    jq -n --rawfile value /run/secrets/agents_password \
        '{path: "f/jobs/results_password", $value, is_secret: true, description: "Password of the database agents"}' |
        call --json @- "$API/w/fin-kit/variables/create" >/dev/null
fi

# last, so a setup that was cut off is done again by the next start
call --json '{"new_name": "fin-kit"}' "$API/w/fin-kit/workspaces/change_workspace_name" >/dev/null
echo "Workspace fin-kit is ready"
