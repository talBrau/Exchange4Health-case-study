# Plan

**Status:** steps 1 to 4 done (`backend/`, see `backend/README.md`). Backtest on the older claims: `backtest.md`. Held-out claims not scored yet. Step 6, the AI reader, is done. `uv run evaluate-reader` on 2026-11-30, one run per model, same prompt: `claude-sonnet-5-5` (the one in use) 7 of 8 readings the same as the answer key, `claude-opus-5-5` 8 of 8. No rule or claim finding differs in either. Sonnet's one difference: on the Summit handbook it also reports 9.5, "Additional billing requirements may apply under your agency's contract", as fitting no rule type (assumption 21). Not tuned away. The real documents were known when the prompt was written, and one run does not show how much answers vary. Step 5 is run once, when the user decides. Next after that: step 7.

For the API step: `Rule.text`, `Finding.title` and an authorization's `units_left` (see `api.md`) are not produced by the engine yet. Finding ids are `C019757-PY03-D09-1`, and D10's `claim_count` is 41; `api.md` examples show `C019757-D09` and 47. Its units suggestion (34 → 32), also in the frontend sample data, no longer exists: C019757 has no value. Suggestions are D04, D07, D08, and D09 for rounding mistakes (an example with two findings resolved: C020537, 9 → 8). A proposal has no `summary`, and its `rule_change` may carry a `message` that must be shown before approval; each of its ends has a quote; storing proposals and approving them is step 7. New in the engine, to add to the API and screens: `Finding.next_step`, `RuleSource.remark`, and an endpoint for the biller to edit a claim (today `api.md` only accepts suggestions).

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
