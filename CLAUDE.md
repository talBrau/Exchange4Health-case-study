# Exchange4Health claims

Checks home care claims before submission: predicts denials, shows every problem with evidence, and suggests a fix when the records support one. AI turns payer documents into rules that a person approves.

**AI reads text. Code decides claims. People approve.**

Take-home exercise, synthetic data only. Status and next step: `context/plan.md`.

## Read only what the task needs

| Working on | Read |
|---|---|
| What we are building, for whom, scope | `context/goal.md` |
| Business terms, how a claim works | `context/domain.md` |
| Ingestion, columns, messy values | `context/data.md` |
| Rules, checker, suggested fixes, denial codes | `context/rules.md` |
| The main flow (AI, code, person) and the rules, explained with real claims, for people | `context/explained.html` |
| What to say in the presentation | `context/talking_points.md` |
| Rule types and their settings (generated) | `context/rule_types.md` |
| Backtest numbers and mismatches | `context/backtest.md` |
| Assistant: questions, results, known problems | `context/assistant_eval.md` |
| Components, entities, code structure | `context/architecture.md` |
| Why something is the way it is | `context/decisions.md` |
| Anything the documents leave open | `context/assumptions.md` |
| Build order, testing, status | `context/plan.md` |
| Commands: run the app (demo or full), tests, backtest | `backend/README.md`, `frontend/README.md` |
| Diagrams for people: ecosystem, billing flow, architecture, UML | `context/overview.html` |
| API endpoints, what the screens receive | `context/api.md` |
| Screens, frontend | `design/NOTES.md` (keep / change / add), then the prototype: view `design/Home Care Claims Check.html`, source `design/Main.dc.html` |
| What the assessors asked for (verbatim, do not edit) | `context/task/brief.md`, `context/task/guidance.md` |
| Original data pack (do not edit) | `data/` |

If our docs disagree with `context/task/` or `data/`, the originals win. Say so and fix our doc.

`archive/` holds originals and superseded notes. Ignore it.

## Always
- No payer names in code. What differs by payer lives in its YAML.
- No LLM call decides a claim.
- Checks never see `Outcome`.
- Process claims in submission order, past and to-check merged.
- Unknown values go to the import report. Never guess.
- Return every finding, never only the first.
- Nothing is submitted, and no rule goes live, without a person.
- Never suggest fewer units just to fit a limit.
- Never tune on past claims submitted on or after 2026-10-13. See `context/plan.md`.
- API key only from the environment. Never in code, docs or git.
- New assumption → `context/assumptions.md`. New design choice → `context/decisions.md`. Same change.
