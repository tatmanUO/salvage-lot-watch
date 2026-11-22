#!/usr/bin/env bash
# All entry points share the MongoDB queue, rate limit and worker lease.
set -euo pipefail
cd -- "$(dirname -- "${BASH_SOURCE[0]}")/.."
docker compose exec -T worker python refresh_worker.py --request
