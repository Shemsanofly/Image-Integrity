# Project Defence Material

| File | Purpose |
|---|---|
| [slides.md](slides.md) | Presentation (15 slides, [Marp](https://marp.app/) Markdown) |
| [slides.pdf](slides.pdf) | Rendered slides |
| [questions-and-answers.md](questions-and-answers.md) | 20 anticipated questions with answers and pointers to evidence |
| [../DEMO.md](../DEMO.md) | Live demonstration script (about 12 minutes), with a fallback plan |

Re-render the slides after editing (requires Node.js and Chrome). Marp reads standard input when it is not a
terminal, so redirect it:

```bash
npx -y @marp-team/marp-cli@4.5.1 docs/defense/slides.md --pdf --allow-local-files -o docs/defense/slides.pdf < /dev/null
```

Suggested timing for a 20-minute slot: slides 1–7 (6 min) → live demo (8 min, slide 8) → slides 9–15
(5 min) → questions.
