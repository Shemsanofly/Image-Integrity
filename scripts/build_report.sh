#!/usr/bin/env bash
# Assemble the report chapters into one Word document (docs/report/build/Image-Integrity-Report.docx).
# Requires pandoc. Diagrams are embedded as PNG (rendered by scripts/render_diagrams.sh).
set -euo pipefail
cd "$(dirname "$0")/../docs/report"
mkdir -p build
CHAPTERS=(00-abstract.md 01-introduction.md 02-literature-review.md 03-requirements.md 04-system-design.md
          05-implementation.md 06-testing-and-results.md 07-limitations-conclusion.md references.md)
{
  printf -- '---\ntitle: "Image Integrity: An Offensive and Defensive Security System"\nsubtitle: "Project Report"\n---\n\n'
  for chapter in "${CHAPTERS[@]}"; do
    # Word cannot render SVG reliably: use the PNG renderings. Links to other repository files become plain text.
    sed -e 's/\(diagrams\/[a-z-]*\)\.svg)/\1.png)/g' "$chapter"
    printf '\n\n'
  done
} > build/report.md
pandoc build/report.md --from gfm+yaml_metadata_block --resource-path=. --toc --toc-depth=2 \
  --lua-filter=../../scripts/report-table-widths.lua \
  -o build/Image-Integrity-Report.docx
rm build/report.md
echo "Wrote docs/report/build/Image-Integrity-Report.docx"
