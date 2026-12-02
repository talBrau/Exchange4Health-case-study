# Plan

**Status:** built and evaluated. Held-out claims scored once (785 of 792 right, `backtest.md`); `predictions.csv` written. Left: demo video and presentation.

## Testing
- Past claims submitted before 2026-10-13 (3,038): build and look into mismatches.
- From 2026-10-13 (792): **score once, at the end.** Do not look at these outcomes to tune anything.
- The ledger still uses all claims in order, with real outcomes for past ones.
- Report: paid/denied accuracy, share of flags that were right, share of denials caught, code accuracy, D99 separately.
- AI bulletin reader: `uv run evaluate-reader` compares its rules with handwritten ones on both bulletins and invented documents.
- Assistant: 29 questions with known answers and traps, read by hand (`assistant_eval.md`).

## Future work: bulletin dates
A second bulletin that starts on the same day or earlier, or cancels a rule from its first day, is blocked. One case is not noticed (assumption 25). In this order:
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
- Code shows the effect (misses fixed, open claims changed); a human approves on the review page. Nothing goes live alone.
- Track false alarms and missed denials per payer over time; a drop suggests an unannounced change.
