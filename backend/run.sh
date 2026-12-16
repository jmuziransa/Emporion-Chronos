#!/usr/bin/env bash
# The Python core's dev runner. Production: the compose service (§30.6).
set -e
cd "$(dirname "$0")"
exec uvicorn app.main:app --host 0.0.0.0 --port 8000 --reload
