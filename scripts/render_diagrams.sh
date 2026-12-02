#!/usr/bin/env bash
# Render docs/report/diagrams/*.mmd to SVG (for Markdown) and PNG (for the Word/PDF build).
# Requires Node.js; downloads @mermaid-js/mermaid-cli on first use.
# If Chrome cannot be downloaded automatically, point to an installed one:
#   CHROME_PATH=/path/to/chrome ./scripts/render_diagrams.sh
set -euo pipefail
cd "$(dirname "$0")/.."
DIR=docs/report/diagrams
CONFIG="$(mktemp)"
trap 'rm -f "$CONFIG"' EXIT
if [ -n "${CHROME_PATH:-}" ]; then
  printf '{"executablePath": "%s", "args": ["--no-sandbox"]}' "$CHROME_PATH" > "$CONFIG"
else
  printf '{"args": ["--no-sandbox"]}' > "$CONFIG"
fi
MMDC="${MMDC:-npx -y @mermaid-js/mermaid-cli@12.2.0}"
backend/.venv/bin/python scripts/generate_er_diagram.py > "$DIR/er-diagram.mmd"
for src in "$DIR"/*.mmd; do
  base="${src%.mmd}"
  $MMDC -q -p "$CONFIG" -b white -i "$src" -o "$base.svg"
  $MMDC -q -p "$CONFIG" -b white -s 2 -i "$src" -o "$base.png"
  echo "rendered $(basename "$base")"
done
