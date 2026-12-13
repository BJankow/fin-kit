#!/usr/bin/env bash
# Builds Tube's image and stamps it with the commit it was built from.
set -euo pipefail

ROOT_DIR="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")/../../.." && pwd)"
cd "$ROOT_DIR"

TUBE_BUILD_COMMIT="$(git rev-parse HEAD)"
# only what goes into the image: an edited README elsewhere must not mark the results
if [[ -n "$(git status --porcelain -- services/tube packages pyproject.toml uv.lock .python-version)" ]]; then
  TUBE_BUILD_UNCOMMITTED=true
else
  TUBE_BUILD_UNCOMMITTED=false
fi
export TUBE_BUILD_COMMIT TUBE_BUILD_UNCOMMITTED

echo "Building from ${TUBE_BUILD_COMMIT:0:7}, uncommitted changes: ${TUBE_BUILD_UNCOMMITTED}"
docker compose -f deploy/compose/compose.yml build tube
