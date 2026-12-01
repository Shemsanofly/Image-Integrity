#!/usr/bin/env bash
# One-time setup: Python virtual environment + backend deps, and frontend deps.
set -euo pipefail
ROOT="$(cd "$(dirname "$0")/.." && pwd)"
PYTHON="${PYTHON:-python3.12}"

cd "$ROOT/backend"
if [ ! -d .venv ]; then
  "$PYTHON" -m venv .venv
fi
.venv/bin/python -m pip install --upgrade pip
.venv/bin/python -m pip install -r requirements-dev.txt

cd "$ROOT/frontend"
npm ci
echo "Setup complete."
