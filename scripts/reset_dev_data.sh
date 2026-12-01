#!/usr/bin/env bash
# Delete the development database and all stored files (originals, versions, submissions, reports).
# The signing key in backend/keys/ is kept. Use this after a schema change between milestones.
set -euo pipefail
cd "$(dirname "$0")/../backend"
read -r -p "Delete backend/data/ and backend/storage/ (all registered images and records)? [y/N] " answer
if [[ "$answer" =~ ^[Yy]$ ]]; then
  chmod -R u+w storage 2>/dev/null || true
  rm -rf data storage
  echo "Development data removed. It will be recreated on next start."
else
  echo "Aborted."
fi
