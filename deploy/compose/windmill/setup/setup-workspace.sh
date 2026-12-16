#!/usr/bin/env bash
# Fills a fresh Windmill: your password, the workspace fin-kit and the agents and jobs kept in
# git. Once the workspace is complete it changes nothing, so it never undoes an edit made in
# Windmill.
set -euo pipefail

source /setup/login.sh
UNFINISHED="fin-kit (setup not finished)"

# Tube starts the processing flow by hand with a token of its own, which may do nothing else
write_tube_token() {
    local file=/run/tube-secrets/windmill_token
    # kept while it still works; a reset Windmill no longer knows it
    if [[ -s "$file" ]] && curl -sf -o /dev/null --config <(printf 'header = "Authorization: Bearer %s"\n' "$(cat "$file")") \
        "$API/w/fin-kit/schedules/get/f/jobs/process_videos"; then
        return
    fi
    call "$API/users/tokens/list" | jq -r '.[] | select(.label == "tube") | .token_prefix' | while read -r prefix; do
        call -X DELETE "$API/users/tokens/delete/$prefix" >/dev/null
    done
    jq -n '{label: "tube", workspace_id: "fin-kit",
            scopes: ["jobs:run:flows:f/jobs/process_videos", "jobs:read", "schedules:read"]}' |
        (umask 077; call --json @- "$API/users/tokens/create" >"$file")
    # Tube runs as the user who owns its secrets folder
    chown --reference=/run/tube-secrets "$file"
    echo "Token for Tube written to tube/data/secrets/windmill_token"
}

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
    write_tube_token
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

write_tube_token

# last, so a setup that was cut off is done again by the next start
call --json '{"new_name": "fin-kit"}' "$API/w/fin-kit/workspaces/change_workspace_name" >/dev/null
echo "Workspace fin-kit is ready"
