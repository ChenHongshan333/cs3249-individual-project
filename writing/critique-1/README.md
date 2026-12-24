# Critique 1: Talking About Code, Acting on Code: Three Gaps in Claude Code

CS3249 Critique 1 (Conversational AI Design Critique) · Chen Hongshan

| File | |
|---|---|
| [`Critique1_Essay.pdf`](Critique1_Essay.pdf) | The written critique (4 pages) |
| [`Critique1_Slides.pdf`](Critique1_Slides.pdf) | Presentation slides: *Wait, are we aligned with each other?* |

**Argument.** Claude Code acts in the file system but reports in the terminal, so three accounts of a session can
diverge: what it did, what it says it did, and what the user believes it did.

- **Did vs. said: over-agency.** Edits beyond the requested scope are reported in the same tone as the requested
  ones (Grice's maxim of quantity; Setlur & Tory, 2022).
- **Said vs. understood: over-confidence.** An expert register sets expectations that make small errors and
  over-long explanations cost more trust (Khadpe et al., 2020).
- **Did vs. believed: approval priced out.** Step-by-step approval would keep users in sync, but on large projects
  it costs more than the errors it prevents. Users switch to automatic mode and rely on the report alone
  (Zamfirescu-Pereira et al., 2023).

**Suggestions.** Declare a file-level scope before acting. Report what was changed, verified and assumed as
separate items. Make review cheap after the fact instead of asking permission before each step.

Back to the [portfolio overview](../../README.md).
