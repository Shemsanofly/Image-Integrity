#!/usr/bin/env bash
# Start backend and frontend for a live demonstration, on a fresh, separate data directory, so the demo
# never touches real data and always starts empty. Press Ctrl+C to stop both servers.
#   ./scripts/run_demo.sh            fresh demo data (previous demo data is deleted)
#   ./scripts/run_demo.sh --keep     continue with the previous demo data
set -euo pipefail
ROOT="$(cd "$(dirname "$0")/.." && pwd)"
DEMO="$ROOT/demo-data"
if [ "${1:-}" != "--keep" ] && [ -d "$DEMO" ]; then
  chmod -R u+w "$DEMO" 2>/dev/null || true
  rm -rf "$DEMO"
fi
mkdir -p "$DEMO"
export IIS_STORAGE_DIR="$DEMO/storage" IIS_DATABASE_PATH="$DEMO/data/demo.db" IIS_SIGNING_KEY_PATH="$DEMO/keys/demo.pem"

(cd "$ROOT/backend" && exec .venv/bin/uvicorn app.main:create_app --factory --host 127.0.0.1 --port 8000) &
BACKEND=$!
(cd "$ROOT/frontend" && exec npx vite --host 127.0.0.1 --port 5173 --strictPort) &
FRONTEND=$!
trap 'kill $BACKEND $FRONTEND 2>/dev/null; wait 2>/dev/null' EXIT INT TERM

for _ in $(seq 1 60); do
  curl -sf http://127.0.0.1:8000/api/health >/dev/null && curl -sf http://127.0.0.1:5173 >/dev/null && break
  sleep 1
done
cat <<MSG

  Demo ready:  http://127.0.0.1:5173
  Sample files: $ROOT/frontend/e2e/fixtures/original.jpg (to register)
                $ROOT/frontend/e2e/fixtures/unregistered.png (never registered)
  Demo data:   $DEMO   (database: $IIS_DATABASE_PATH)
  Script:      docs/DEMO.md        Stop: Ctrl+C

MSG
wait
