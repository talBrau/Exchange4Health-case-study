# Plan

**Status:** steps 1 to 4 done (`backend/`, see `backend/README.md`). Backtest on the older claims: `backtest.md`. Held-out claims not scored yet. Step 6, the AI reader, is done. Real runs of `uv run evaluate-reader`, one each, never tuned:

| Date | Model | Same as the answer key | Different |
|---|---|---|---|
| 2026-11-30 | `claude-opus-5-5` | 8 of 8 | |
| 2026-11-30 | `claude-sonnet-5-5` | 7 of 8 | Summit 9.5 ("Additional billing requirements may apply under your agency's contract") also reported as fitting no rule type (assumption 21) |
| 2026-12-01 | `claude-sonnet-5-5` (in use), 3 more invented cases | 11 of 11 | |

No rule and no claim finding differed in any run. The instructions were the same; between the last two runs only upper bounds were added to three settings. Sonnet's answer on Summit 9.5 therefore varies, and one good run does not mean it always passes. The real documents were known when the prompt was written.

Step 5 is run once, when the user decides. Next after that: step 7.

For the API step: `Rule.text`, `Finding.title` and an authorization's `units_left` (see `api.md`) are not produced by the engine yet. Finding ids are `C019757-PY03-D09-1`, and D10's `claim_count` is 41; `api.md` examples show `C019757-D09` and 47. Its units suggestion (34 → 32), also in the frontend sample data, no longer exists: C019757 has no value. Suggestions are D04, D07, D08, and D09 for rounding mistakes (an example with two findings resolved: C020537, 9 → 8). A proposal has no `summary`, and its `rule_change` may carry a `message` that must be shown before approval; each of its ends has a quote; storing proposals and approving them is step 7. Approval must write two things: the new version file, and `payer.yaml` if the proposal brings a denial code new to the payer (its `priority` is there, not in the version file; `apply` gives the order to write). Do both or neither: the loader refuses a version with a code missing from `priority`. The order is shared by all versions, which is harmless, since older ones do not use the code. A check that is ok can have a message (`no_gap`, `priority_known`): show it before approval; it does not block. New in the engine, to add to the API and screens: `Finding.next_step`, `RuleSource.remark`, and an endpoint for the biller to edit a claim (today `api.md` only accepts suggestions).

Step 7, part 1 (claims, payers, documents API; screens connected) is done, so the paragraph above is only open where it concerns proposals. Part 2: bulletins and proposals API, approving a rule. Until then those screens use sample data.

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
