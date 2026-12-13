# Sourced by the scripts beside it: sets URL, API and EMAIL and talks to Windmill's API.
URL=http://windmill:8000
API="$URL/api"
EMAIL=admin@windmill.dev

# passwords go through stdin, never through arguments, which other processes can see
login() { jq -n --arg email "$EMAIL" --arg password "$1" '$ARGS.named' | curl -sf --json @- "$API/auth/login"; }
call() { curl -sS --fail-with-body --config <(printf 'header = "Authorization: Bearer %s"\n' "$TOKEN") "$@"; }
