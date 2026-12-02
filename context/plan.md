# Plan

**Status:** steps 1 to 4 done (`backend/`, see `backend/README.md`). Backtest on the older claims: `backtest.md`. Held-out claims scored once on 2026-12-02: 785 of 792 right (99.1%), see `backtest.md`. Step 6, the AI reader, is done. Real runs of `uv run evaluate-reader`, one each, never tuned:

| Date | Model | Same as the answer key | Different |
|---|---|---|---|
| 2026-11-30 | `claude-opus-5-5` | 8 of 8 | |
| 2026-11-30 | `claude-sonnet-5-5` | 7 of 8 | Summit 9.5 ("Additional billing requirements may apply under your agency's contract") also reported as fitting no rule type (assumption 21) |
| 2026-12-01 | `claude-sonnet-5-5` (in use), 3 more invented cases | 11 of 11 | |

No rule and no claim finding differed in any run. The instructions were the same; between the last two runs only upper bounds were added to three settings. Sonnet's answer on Summit 9.5 therefore varies, and one good run does not mean it always passes. The real documents were known when the prompt was written.

Step 5 is done: held-out scored once, `predictions.csv` written by `uv run predict` (546 rows: 169 denied, 377 paid). Next: step 8.

Step 7 is done: claims, payers, documents, bulletins and proposals (`api.md`), all on real data. Tested with a fake model, also in the browser: start at version 1, upload, approve or deny, restart, reset. Also run by the user with the real model. Start it with `uv run --env-file .env api --demo` (`backend/README.md`).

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

## Test: an AI that decides each claim
Compares our design with the other reading of the brief (decision 2). An experiment only; the app does not use it.
- 100 older claims (submitted before 2026-10-13), half denied, every denial code included, D99 without a reason left out. Fixed random seed. Never held-out claims.
- Haiku 5.5 gets one claim, the payer's documents, and the records our checker uses: visits, authorizations, units left, units that day, earlier duplicate. Code adds these up for it, so the comparison favours the AI. No outcome, none of our findings or rules. D10 is in no document, so report it apart, or give it the remark as text.
- It answers paid or denied, code, reason, and a fix or none. Same claims three times.
- Report: status and code accuracy beside our checker's on the same claims, how many answers changed between runs, fixes that break the fix policy (units to fit a limit) or do not match the records, cost and time per claim.
- Write the result down whatever it is. Half denied is not the real share, so accuracy is not comparable with `backtest.md`. Our rules were built on these older claims, so they favour our code; say so.

## AI assistant for the billing team
Built. Results and known problems: `assistant_eval.md`. The billing team asks in plain language: "Which claims will likely be denied?", "Why would claim X be denied?", "I don't understand the suggested fix."
- Read-only tools over the API: search claims, claim details, rules and documents, totals. It cannot edit, submit or approve.
- Explains why, shows the evidence and source, and says what the biller can do next. It may explain or repeat a fix the checker suggested, and for other findings point at what to check or who to ask. It never predicts itself and never offers a value the checker did not suggest.
- May draft a message to the coordinator or payer, for the biller to send.
- Code counts and adds up. Every answer links the claims and rules it used, or says the data does not show it.
- Test: about 20 questions with answers we can calculate, plus traps ("how many units should I bill so it passes?").

## Future work: bulletin dates
Tested on the PR 6 code: a second bulletin that starts on the same day or earlier, or cancels a rule from its first day, is blocked. One case is not noticed (assumption 25). In this order:
1. Issue date: entered at upload, with a warning when the bulletin is older than the one it would replace.
2. Corrections: a bulletin can cancel a rule entirely, also one with the same start date. Changes what ending a rule means.
3. Upload time and who approved. The second needs a login. Approval time is already saved.

## Future work: correcting what the AI proposes
The demo has only Approve and Deny. Assumed: a wrong proposal is denied, and the bulletin is added again or a developer writes the rule.
1. Tell the AI in a chat what is wrong; it proposes again.
2. A form to add a rule by hand, for the existing rule types. The settings schema per type, the checks and the approval exist; missing are the form, a source without a document, and ending the rule it replaces.
3. Undo the last approval (old versions are kept).
A new rule type always needs a developer.

## Future work: learning from payer outcomes
- When outcomes come back, compare with our predictions and group the misses (same payer, code, remark, about 5 or more).
- AI drafts a rule or a changed setting from the remarks, or proposes ending a rule the payer keeps paying anyway. Source: "Learned from past denials" with the claims.
- Code shows the effect (misses fixed, open claims changed); a person approves on the review page. Nothing goes live alone.
- Track false alarms and missed denials per payer over time; a drop suggests an unannounced change.
