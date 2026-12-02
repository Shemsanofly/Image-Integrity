# Image Integrity: An Offensive and Defensive Security System

**Academic project report.** Chapters are separate Markdown files so they can be read on GitHub (where the
SVG diagrams render) or built into a single Word document with `scripts/build_report.sh`.

## Contents

| Chapter | File |
|---|---|
| Abstract | [00-abstract.md](00-abstract.md) |
| 1. Introduction | [01-introduction.md](01-introduction.md) |
| 2. Literature Review | [02-literature-review.md](02-literature-review.md) |
| 3. System Requirements | [03-requirements.md](03-requirements.md) |
| 4. System Design | [04-system-design.md](04-system-design.md) |
| 5. Implementation | [05-implementation.md](05-implementation.md) |
| 6. Testing and Experimental Results | [06-testing-and-results.md](06-testing-and-results.md) |
| 7. Limitations, Conclusion and Future Work | [07-limitations-conclusion.md](07-limitations-conclusion.md) |
| References | [references.md](references.md) |

Supporting material:

* [`diagrams/`](diagrams/): Mermaid sources (`.mmd`) with rendered SVG and PNG
* [`figures/`](figures/): application screenshots captured from the running system
* [`../EVALUATION.md`](../EVALUATION.md) and [`../evaluation/results/`](../evaluation/results/report.md): evaluation method, generated report and raw data
* [`../DEMO.md`](../DEMO.md): repeatable demonstration script
* [`../ROLE_SEPARATION.md`](../ROLE_SEPARATION.md): attacker / defender separation and permission matrix
* [`../defense/`](../defense/): presentation slides and anticipated questions
* [`../milestones/`](../milestones/): delivery report for each milestone
* [`../IMPLEMENTATION_PLAN.md`](../IMPLEMENTATION_PLAN.md): design decisions D1–D48

## Required documentation items (§14 of the brief)

| # | Item | Location |
|---|---|---|
| 1 | Project abstract | Abstract |
| 2 | Background of the study | §1.1 |
| 3 | Problem statement | §1.2 |
| 4 | General and specific objectives | §1.3 |
| 5 | Research questions | §1.4 (answered in §6.5) |
| 6 | Project scope | §1.5 |
| 7 | Literature review | Chapter 2 |
| 8 | System requirements | §3.1–§3.2 |
| 9 | Functional and non-functional requirements | §3.3–§3.4 |
| 10 | System architecture | §4.1 |
| 11 | Use-case diagram | §4.2, Figure 4.2 |
| 12 | Activity diagram | §4.3, Figures 4.3–4.4 |
| 13 | Sequence diagram | §4.4, Figures 4.5–4.6 |
| 14 | Database ER diagram | §4.5, Figure 4.7 |
| 15 | Implementation methodology | §5.1 |
| 16 | Offensive and defensive module descriptions | §5.3–§5.4 |
| 17 | Testing methodology | §6.1 |
| 18 | Experimental results | §6.3–§6.5 |
| 19 | Limitations | §7.1 |
| 20 | Conclusion and future improvements | §7.2–§7.4 (implemented vs future: §7.3) |

## Building a single document

```bash
./scripts/build_report.sh
```

The script writes `docs/report/build/Image-Integrity-Report.docx` (requires pandoc). To re-render the
diagrams after editing a `.mmd` file:

```bash
./scripts/render_diagrams.sh
```

## Integrity of this report

* Every measured number in Chapter 6 is copied from the generated evaluation report. A script checked that
  each one appears there.
* The ER diagram is generated from the code.
* Requirement-to-test references in Chapter 3 were checked against the test suite.
* Literature references were limited to sources that could be identified precisely; see the note in
  [references.md](references.md).
