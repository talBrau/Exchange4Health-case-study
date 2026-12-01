# Goal

**Problem.** Every payer has its own changing rules. Checking claims by hand is slow, and denied claims cost agencies time and cash.

**User.** The billing person at a home care agency.

**What good looks like**
- Predicts paid or denied, and the code, correctly on past claims it was not tuned on.
- A flag is usually right, so billers trust it.
- Every flag shows the reason, the evidence and the source.
- A payer changes a rule → the rules change, usually without code changes.

## Scope

| Build | Only if time allows | Not building |
|---|---|---|
| Data ingestion | AI assistant for the billing team, read-only, grounded in findings and sources (`plan.md`; built) | Real submission to payers |
| Rules engine, YAML per payer | Proposing rules from new denials | Fixing claims after a real denial |
| Checker and suggested fixes | Agent that writes a new rule type and opens a PR | Claims decided by an LLM |
| Backtest and `predictions.csv` | | Free-form rule language |
| AI bulletin reader with approval | | Logins, multi-tenancy, deployment |
| Claims page, Rules page | | Questions-to-SQL assistant |

If time gets tight, cut the Rules page to the bulletin review. Keep the engine and the backtest.

## Screens
Prototype: `design/Home Care Claims Check.html`. What to keep and change: `design/NOTES.md`.

- **Claims:** tabs Not submitted, Paid, Denied. Open a claim to see findings, evidence, source, suggested fix (accept or dismiss).
- **Rules:** active rules per payer with their source. New bulletin → AI proposal beside the bulletin → person approves or rejects.

## Deliverables
Code, README with assumptions, design sketch, `predictions.csv` (`claim_id,status,denial_code`), 10-minute demo. Details: `task/guidance.md`.
