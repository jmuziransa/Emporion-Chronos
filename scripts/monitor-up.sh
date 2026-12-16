#!/usr/bin/env bash
# Bring up the WorldMonitor monitor compose profile (Plan §16.3, D52).
#
# The monitor runs UNMODIFIED from its own vendored compose file
# (monitoring/worldmonitor/docker-compose.yml): app + Redis (256 MB LRU) +
# redis-rest + the relay that seeds keyless public sources every 15 minutes,
# mapped to host port 3080. Updates are mirror re-syncs, never patches.
#
# Four operator-generated secrets are required at start:
#   REDIS_PASSWORD, REDIS_TOKEN, WM_SESSION_SECRET, RELAY_SHARED_SECRET
set -euo pipefail
cd "$(dirname "$0")/.."

missing=()
for var in REDIS_PASSWORD REDIS_TOKEN WM_SESSION_SECRET RELAY_SHARED_SECRET; do
    if [ -z "${!var:-}" ]; then missing+=("$var"); fi
done
if [ ${#missing[@]} -gt 0 ]; then
    echo "missing operator-generated secrets: ${missing[*]}" >&2
    echo "generate them (e.g. openssl rand -hex 24) and export before running." >&2
    exit 1
fi

# the vendored compose, verbatim; the image tag is pinned by the mirror
docker compose -f monitoring/worldmonitor/docker-compose.yml up -d
echo "monitor stack up — http://localhost:3080 (embed: /embed)"
