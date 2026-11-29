# Architecture

Stack: Python, Pydantic, SQLite, FastAPI, React.

| Component | Responsibility | In → out |
|---|---|---|
| `domain` | Entities, no I/O | |
| `ingestion` | Read, normalize, validate, dedupe | files → entities + import report |
| `storage` | Save and look up entities | entities ↔ SQLite |
| `rules` | Load and validate YAML, rules active on a date | YAML → `RuleSet` |
| `engine` | Context, rule types, checker, ledger | claims + `RuleSet` → `CheckResult` |
| `fixes` | Suggest a correction | findings + context → `Suggestion` |
| `authoring` | **The only AI part** | document → `RuleProposal` |
| `evaluation` | Backtest, metrics | results → report, `predictions.csv` |
| `api` | HTTP endpoints for the screens | |
| `frontend` | Claims and Rules screens | |

Folders: `backend/` holds every Python component above, `frontend/` the React app, `design/` the Claude Design prototype (reference only, see `design/NOTES.md`).

Dependencies point inward: `domain` imports no other component. Rule types know nothing about CSV, HTTP or Claude.

Extending: new source = new ingestion adapter. New payer = YAML + aliases. New kind of rule = new `RuleType` class + test.

## Classes

```mermaid
classDiagram
  Payer "1" *-- "*" RuleSet
  RuleSet "1" *-- "*" Rule
  Rule "*" --> "1" RuleType
  RuleType <|-- FilingLimit
  RuleType <|-- ModifierRequired
  Payer "1" -- "*" Claim
  Payer "1" -- "*" Authorization
  Claim "*" --> "0..1" Authorization
  Claim "*" -- "*" Visit
  Claim "1" -- "0..1" Outcome
  Claim "1" -- "1" CheckResult
  CheckResult "1" *-- "*" Finding
  Finding "*" --> "1" Rule : breaks
  Finding "*" --> "0..1" Suggestion
  class RuleType {
    <<abstract>>
    check(claim, rule, ctx)
  }
  class RuleSet {
    active_on(date)
  }
```

- `Outcome` is separate from `Claim`, so checks cannot see the answer.
- `Rule`: type, settings, denial code, effective from/to, source.
- `RuleSource`: document + exact quote, or supporting claim IDs.
- `RuleProposal`: proposed rules, source, status (pending, approved, rejected).
- `CheckContext`: the claim's visits, authorization, and the ledger when it was submitted.
- `Ledger`: units used per authorization, paid units per patient-day, claims already seen.

## Checker
1. Merge past and to-check claims, in submission order.
2. For each: build context, run the payer's rules active on the date of service, collect all findings.
3. Update the ledger: past claims with their **real** outcome, to-check claims with our **prediction**. Only paid claims use units; every claim counts as seen.
4. The payer's priority order picks the one predicted code.
5. Accepting a fix re-runs all open claims, since it can change later ones.

## Ingestion
Adapter → normalizer → validator → dedupe → repository. Drop only rows identical after normalizing; same ID with different content sets aside every copy. Payer aliases come from `backend/config/payers.yaml`. Unreadable rows go to the import report (no screen).
