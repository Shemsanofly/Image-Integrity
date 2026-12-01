#!/usr/bin/env bash
# Start the API on http://127.0.0.1:8000 (OpenAPI docs at /docs).
set -euo pipefail
cd "$(dirname "$0")/../backend"
exec .venv/bin/uvicorn app.main:create_app --factory --host 127.0.0.1 --port "${PORT:-8000}" "$@"
