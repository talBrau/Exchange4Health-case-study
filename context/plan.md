# Plan

**Status:** steps 1 to 4 done (`backend/`, see `backend/README.md`). Backtest on the older claims: `backtest.md`. Held-out claims not scored yet. Step 6, the AI reader, is done. Real runs of `uv run evaluate-reader`, one each, never tuned:

| Date | Model | Same as the answer key | Different |
|---|---|---|---|
| 2026-11-30 | `claude-opus-5-5` | 8 of 8 | |
| 2026-11-30 | `claude-sonnet-5-5` | 7 of 8 | Summit 9.5 ("Additional billing requirements may apply under your agency's contract") also reported as fitting no rule type (assumption 21) |
| 2026-12-01 | `claude-sonnet-5-5` (in use), 3 more invented cases | 11 of 11 | |

No rule and no claim finding differed in any run. The instructions were the same; between the last two runs only upper bounds were added to three settings. Sonnet's answer on Summit 9.5 therefore varies, and one good run does not mean it always passes. The real documents were known when the prompt was written.

Step 5 is run once, when the user decides. Next: step 5, then step 8.

Step 7 is done: claims, payers, documents, bulletins and proposals (`api.md`), all on real data. Tested with a fake model, also in the browser: start at version 1, upload, edit, approve, restart, reset. **Not run: the demo with the real model** (no key in that environment). Start it with `uv run --env-file .env api --demo PY02 1` (`backend/README.md`).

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
