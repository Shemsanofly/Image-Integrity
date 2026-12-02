# Milestone 6 — Academic Documentation: Delivery Report

**Date:** 2026-12-02
**Scope (from the plan):** complete diagrams, complete documentation, prepare a repeatable demonstration,
prepare project defence material.

## 1. What was delivered

### Academic report (`docs/report/`)

Eight chapters plus references, covering all 20 documentation items of §14 of the brief. The mapping table
is in `docs/report/README.md`.

| Chapter | Content |
|---|---|
| Abstract | Problem, approach, key results with intervals, limits |
| 1 Introduction | Background, problem statement, general and specific objectives (each mapped to its section), research questions RQ1–RQ6, scope (in and out) |
| 2 Literature review | Integrity vs authenticity vs provenance; hash functions; Ed25519; file integrity monitoring; image forensics; perceptual hashing; C2PA; formats and metadata; secure upload handling; interval estimation; positioning table |
| 3 Requirements | Stakeholders, operating requirements, 20 functional and 16 non-functional requirements, each traced to code, tests and status (Implemented / Partial) |
| 4 System design | Architecture, use cases, two activity diagrams, two sequence diagrams, ER diagram, API design, threat model, storage layout |
| 5 Implementation | Methodology (milestones, fault injection, defects found and fixed), stack with pinned versions, offensive and defensive modules, UI; 7 figures |
| 6 Testing and results | Test levels and inventory, how the tests were tested, acceptance demonstration, experimental method, results, answers to RQ1–RQ6 |
| 7 Limitations and conclusion | 10 inherent limitations with evidence; implementation and evaluation limitations; conclusion per objective; implemented vs future, kept separate; future-work table |

* **Diagrams:** 7 Mermaid sources with rendered SVG and PNG (`scripts/render_diagrams.sh`). The ER diagram is
  generated from the ORM models (`scripts/generate_er_diagram.py`).
* **Figures:** 11 screenshots captured by driving the running application through the demonstration flow.
* **Word build:** `scripts/build_report.sh` produces `docs/report/build/Image-Integrity-Report.docx` (51 pages
  when converted to PDF), with a pandoc filter that sizes table columns by their content.

### Demonstration

* `scripts/run_demo.sh` starts backend and frontend on a fresh, separate `demo-data/` directory (git-ignored).
* `docs/DEMO.md` is a timed, roughly 12-minute script covering acceptance criteria 1–14, with expected
  results, a copy-paste command that simulates the database attacker, and recovery steps. The fallback is
  the automated browser test.

### Defence material (`docs/defense/`)

* `slides.md` / `slides.pdf`: a 15-slide Marp deck (problem, scope, architecture, modules, classification,
  demo, evaluation, results, limits, how the tests were tested, limitations, future work, conclusion).
* `questions-and-answers.md`: 20 anticipated questions with honest answers and pointers to evidence.

## 2. How the documentation was checked

| Check | Result |
|---|---|
| Every measured number in the results sections (`EVALUATION.md`, report §6.4) appears in the generated evaluation report | script check: no mismatches |
| Every test name cited in the requirements traceability exists | script check: all found |
| API operation count | taken from the OpenAPI schema (24), after an initial wrong count (23) was corrected |
| ER diagram matches the schema | generated from the models |
| Diagrams render | all 7 rendered with mermaid-cli and visually reviewed; the use-case diagram was restyled (actors distinct from use cases; attacker modelled as an external threat) and the attack diagram corrected (output-size limit) |
| Word document | 17 embedded images, all chapters present, no SVG references; converted to PDF and reviewed. Table columns were initially cramped, which was fixed with the width filter |
| Demo commands | `run_demo.sh` started both servers; the attacker command from `DEMO.md`, run exactly as written, altered one record and the reference became untrusted |
| Slides | rendered and visually reviewed (an image path and line breaks were fixed) |
| Literature | limited to precisely identifiable sources; a note asks for verification against publisher records before submission |
| Overclaiming | one sentence in §6.4.3 was corrected: the "re-pointed columns" scenario is caught by the consistency check against the signed record, not by the signature itself |

## 3. Test results (final state)

| Suite | Result |
|---|---|
| Backend pytest | 217 passed |
| Frontend type-check, Vitest, build | clean, 18 passed, built without warnings |
| Browser acceptance test (Playwright) | 1 passed (criteria 1–14) |

Milestone 6 changed no application code.

## 4. Files

```
docs/report/{README,00-abstract,01-introduction,02-literature-review,03-requirements,04-system-design,
             05-implementation,06-testing-and-results,07-limitations-conclusion,references}.md
docs/report/diagrams/{architecture,use-case,activity-verification,activity-attack,sequence-registration,
                      sequence-verification,er-diagram}.{mmd,svg,png}
docs/report/figures/fig-01 … fig-11 (.png)
docs/report/build/Image-Integrity-Report.docx
docs/DEMO.md   docs/defense/{README.md,slides.md,slides.pdf,questions-and-answers.md}
scripts/{generate_er_diagram.py,render_diagrams.sh,build_report.sh,report-table-widths.lua,run_demo.sh}
docs/milestones/milestone-6.md
```

Modified: `README.md`, `.gitignore`, `docs/IMPLEMENTATION_PLAN.md` (decisions D41–D44).

## 5. Outstanding items for the author

1. **References.** Check each entry against the publisher's record and apply the institution's citation
   style. Add sources from the institution's library where the department expects a broader review.
2. **Institutional front matter.** Add the title page, declaration, acknowledgements and supervisor details
   required by the institution; these are not included.
3. **Slides.** The source URL on the title slide assumes the repository is accessible to the audience.
4. **Rebuilding.** The Word document is generated. After editing chapters, rebuild it with
   `./scripts/build_report.sh`, and render the diagrams again if a `.mmd` file changed.
