#!/usr/bin/env bash
# UI acceptance test (specification §17) in a real browser, against throwaway backend data.
# First run on a new machine: (cd frontend && npx playwright install chromium)
set -euo pipefail
ROOT="$(cd "$(dirname "$0")/.." && pwd)"
export E2E_DATA_DIR="$(mktemp -d)"
trap 'chmod -R u+w "$E2E_DATA_DIR" 2>/dev/null; rm -rf "$E2E_DATA_DIR"' EXIT
cd "$ROOT/frontend"
npx playwright test --trace off "$@"
