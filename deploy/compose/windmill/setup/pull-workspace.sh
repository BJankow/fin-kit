#!/usr/bin/env bash
# Copies the agents, jobs and schedules from Windmill into workspace/, for git to track.
set -euo pipefail

source /setup/login.sh
TOKEN="$(login "$(cat /run/secrets/admin_password)")"

cd /workspace
wmill sync pull --yes --base-url "$URL" --workspace fin-kit --token "$TOKEN"
chown -R "$WINDMILL_UID:$WINDMILL_GID" /workspace
