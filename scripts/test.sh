#!/usr/bin/env bash
# Run all automated checks: backend pytest, frontend type-check, unit tests and production build.
set -euo pipefail
ROOT="$(cd "$(dirname "$0")/.." && pwd)"
echo "== Backend tests =="
(cd "$ROOT/backend" && .venv/bin/python -m pytest)
echo "== Frontend type-check, tests, build =="
(cd "$ROOT/frontend" && npm run typecheck && npm test && npx vite build)
