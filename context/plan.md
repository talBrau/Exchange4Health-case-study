# Plan

**Status:** steps 1 and 2 done (`backend/`, see `backend/README.md`). Every row loads or is dropped as identical; counts match `data.md`. Next: step 3.

1. Skeleton and entities → verify: imports and types pass
2. Ingestion → verify: every row is loaded, dropped as identical, or in the report; counts add up to `data.md`
3. Rules, checker, fixes → verify: unit tests pass, including boundaries
4. Backtest on the older 80% → verify: each mismatch group explained
5. Score on the newest 20%, write `predictions.csv` → verify: 546 rows, one per claim
6. AI bulletin reader → verify: reproduces both bulletins, proposes nothing when there is no rule change
7. API and screens (from `design/NOTES.md`) → verify: accept-fix and approve-rule flows work end to end
8. README and demo script

## Testing
- Past claims submitted before 2026-10-13 (3,038): build and look into mismatches.
- From 2026-10-13 (792): **score once, at the end.** Do not look at these outcomes to tune anything. (D10 was found on the full history before this rule existed.)
- The ledger still uses all claims in order, with real outcomes for past ones.
- Report: paid/denied accuracy, share of flags that were right, share of denials caught, code accuracy, D99 separately.
