#!/bin/sh
set -eu
cd "$(dirname "$0")/.."
exec docker compose -p utblib-college --env-file .env.college \
    -f compose.server.yaml -f compose.circulation.yaml -f compose.college.yaml "$@"
