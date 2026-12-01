# Architecture

Stack: Python, Pydantic, SQLite, FastAPI, React.

| Component | Responsibility | In → out |
|---|---|---|
| `domain` | Entities, no I/O | |
| `ingestion` | Read, normalize, validate, dedupe | files → entities + import report |
| `storage` | Save and look up entities, billers' work, proposals | entities ↔ SQLite |
| `rules` | Load and validate YAML, rules active on a date | YAML → `RuleSet`; `RuleFiles` writes the copy with an approved version |
| `engine` | Context, rule types, checker, ledger | claims + `RuleSet` → `CheckResult` |
| `fixes` | Suggest a correction | findings + context → `Suggestion` |
| `authoring` | AI: reads a document, proposes rules | document → `RuleProposal` |
| `assistant` | AI: answers the billing team's questions from read-only lookups | question → answer, sources |
| `evaluation` | Backtest, metrics | results → report, `predictions.csv` |
| `service` | What the screens can do: list, edit, suggestions, submit, payers, proposals | entities + biller's work → JSON shapes |
| `api` | HTTP endpoints for the screens, routes only | |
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
  CheckResult "1" *-- "*" Suggestion
  Finding "*" --> "1" Rule : breaks
  Finding "1" *-- "*" Evidence
  Suggestion "*" --> "1..*" Finding : resolves
  Rule "1" --> "1" RuleSource
  RuleSource "*" --> "0..1" SourceDocument
  RuleProposal "*" --> "1" SourceDocument
  RuleProposal "1" *-- "*" Rule : adds
  RuleProposal "1" *-- "*" RuleEnd : ends
  class RuleType {
    <<abstract>>
    check(claim, rule, ctx)
    fix(claim, settings, ctx)
  }
  class RuleSet {
    active_on(date)
  }
```

- `Outcome` is separate from `Claim`, so checks cannot see the answer.
- `Rule`: type, settings, denial code, effective from/to (both included; no start = since always, as manuals give none), source.
- `RuleSource`: document + exact quote, or supporting claim IDs with the payer's remark on them.
- `SourceDocument`: kind (manual or bulletin), payer, title, text.
- `RuleProposal`: result (`rule_change`, `no_change`, `new_type_needed` + message), rules it adds, rules it ends with their new last day and quote (`RuleEnd`), source document, status (pending, approved, rejected). Only a `rule_change` adds or ends anything; it may also have a message, for the part of the document no rule type fits.
- `Finding`: id (unique within the result), rule, message, evidence. `Evidence`: what the claim says / the record or rule / what that says, e.g. "34 units" / "Visit" / "32 units (483 min)".
- `Suggestion`: field, current value (none if empty), proposed value, reason, and the findings it resolves. Kept once on `CheckResult`, since one fix can clear several findings.
- `CheckContext`: the claim's visits, authorization, and the ledger when it was submitted.
- `Ledger`: units used per authorization, paid units per patient-day, claims already seen.

## Checker
1. Merge past and to-check claims, in submission order.
2. For each: build context, run the payer's rules active on the date of service, collect all findings.
3. Try the fixes the rule types propose, by checking the claim again with each.
4. Update the ledger: past claims with their **real** outcome, to-check claims with our **prediction**. Only paid claims use units; every claim counts as seen.
5. The payer's priority order picks the one predicted code.
6. Accepting a fix re-runs all open claims, since it can change later ones.

## Authoring
1. Request: instructions + rule types, the payer's current rules (no quotes), the document as a separate block.
2. Model → draft: rules to add, rules to end, requirements no type fits. Each with a quote.
3. Code builds the `RuleProposal` (ids, denial codes, result). An unreadable answer gives no proposal, and says why.
4. Checks, reusing `rules` validation on the rule set the proposal would give: `schema_valid`, `quote_found`, `no_conflict`. Two notes that never block: `no_gap` (days a replaced rule covered and its replacements do not) and `priority_known` (a code new to the payer, put last by `apply`).
5. Out: a pending proposal with its checks and the raw answer. `apply` computes the new rule set; nothing is saved or activated.

The model is a plain function, so tests pass a fake one. `evaluation/reader.py` compares readings with the handwritten rules.

## From bulletin to rule
1. `POST /bulletins`: the model reads in a thread, `ProposalStore` saves document, answer and proposal together.
2. `ProposalService` shows it: the same checks again on every look, the changes in sentences (`changes.py`), and `ClaimService.preview`, which checks all claims with the new rules and changes nothing.
3. Approve: new folder with the new version → normal loader → preview → decision in SQLite (the switch) → memory. See `decisions.md` 53.

## Assistant
1. `POST /assistant` (`api/assistant.py`): the conversation, sent by the browser, and the claim that is open.
2. Model call in a thread → lookups it asks for, on the loop → again, at most 6 rounds and 2 minutes. `Reads` is all it has: nine functions of the services that only read.
3. Code counts and adds up, and makes the sources and links. See `decisions.md` 80 to 86, results in `assistant_eval.md`.

## Ingestion
Adapter → normalizer → validator → dedupe → repository. Drop only rows identical after normalizing; same ID with different content sets aside every copy. Payer aliases come from `backend/config/payers.yaml`. Unreadable rows go to the import report (no screen).
