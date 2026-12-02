# Decisions

1. **Check before submission.** Preventing a denial beats fixing one, and the data supports it.
2. **Code decides claims, AI reads documents.** The brief's "AI assistant" could mean an AI that gets each claim and the rules. We use AI where the input is text (new rule documents) and code where it is numbers and lookups (claims):
   - Minutes, units left, dates and modifiers are arithmetic and lookups. Code caught all 747 older denials that had a reason.
   - Same claim, same answer. Our AI reader gave different answers on one sentence between runs (Summit 9.5).
   - Every finding traces to a rule, its source and a record.
   - Claims depend on earlier ones (units left, daily total, duplicates): code has to keep the running totals anyway.
   - An AI mistake in a rule is caught once, at approval. A mistake per claim would spread over thousands of claims.
   - No per-claim cost. Not the main reason: a small model per claim is cheap.

   Not proven yet that an AI per claim does worse: see the test in `plan.md`. Where AI helps per claim is explaining and answering questions (the assistant, `plan.md`).
3. **Rule types in code, settings in YAML.** A free-form condition language would need joins, sums and running balances, so it would become a programming language. A bulletin usually changes only YAML; settings schemas stop YAML and code drifting apart.
4. **No payer classes.** Payers differ by rules, not by code.
5. **AI proposals are checked by code first** (schema, exact quote), then approved by a person who sees which claims change.
6. **Show every finding.** Fixing one of two problems still gets the claim denied.
7. **Two outcomes per finding:** suggest a fix, or show only. No severity levels.
8. **No fix that lowers units to fit a limit** (D02, D06, D10). The documents do not say it is allowed. D09 only for rounding, see 31.
9. **Nothing is submitted automatically.** The biller may submit a claim that still has findings, after a confirmation that names them: our prediction can be wrong.
10. **No model training.** Rules come from documents; D10 and the priority order come from history.
11. **Priority order per payer, in config.** One global order does not fit: where D07 or D08 occur with D09, the reported code varies.
12. **Not Streamlit.** FastAPI + React fits the screens we want.
13. **Docs are read on demand** through the table in `CLAUDE.md`.
14. **Payer aliases in `backend/config/payers.yaml`, not on `Payer`.** Only ingestion needs them; a new payer or alias is a config change.
15. **Duplicates compared after normalizing.** Rows that differ only in format (date style, alias) are the same claim. Same ID with different content, or one claim ID in both claim files: every copy is set aside, none loaded, since we cannot know which is right.
16. **One `claims` table for past and to-check claims.** A claim to check is one with no outcome. The checker merges them anyway.
17. **`ingest` rebuilds the database each run.** Repeatable; the CSV files are the source of truth.
18. **Money is `Decimal`, stored as text.** Exact round trip.
19. **A rule's `effective_to` is its last day, included.** A bulletin from 2026-08-01 ends the old rule on 2026-07-31. No `effective_from` means in force since always: manuals give no start date.
20. **A broken row is set aside, a broken file stops the import.** A row with too few or too many values goes to the report; a missing column stops before anything is saved, naming the file and column.
21. **Suggestions live once on `CheckResult` and name the findings they resolve**, by a finding ID unique within the result. Each must resolve at least one.

22. **Each rule set version is a complete file.** Repeats rules, but a version can be read, compared and run on its own, which the AI reader's answer key needs. Versions differ only by ended and added rules (tested).
23. **The priority order is part of the payer's config, not of a version.** Documents do not give it; it is learned from past claims. Settled in `backtest.md`.
24. **A rule type owns its fix** (`breach` and `fix` side by side). `fixes` tries each proposal by checking the claim again, so what it resolves is computed, never a table.
25. **Rule types get a read-only view of the ledger**, which holds totals and claim ids, no outcomes. The checker is the only engine code that imports `Outcome`, and reads it after the claim is checked.
26. **One checker for everything.** Re-check after a fix and preview of a rule change are `check_open(claims, outcomes)` with edited claims or another rule set. The whole run takes about 0.1 s, so nothing is updated incrementally.
27. **Open claims stay in the ledger with our prediction**, although one wrong prediction can cause a wrong D02 (see `backtest.md`). Leaving them out is worse.
28. **Finding id = claim id + rule id**, stable when a claim is checked again. Two rules can share a denial code, so the code alone is not unique.
29. **The learned rule lists only older claims as support** (41, not 47), so the held-out claims stay out of the rule set.
30. **A rule's denial code is data, not tied to its type.** A payer may report any code; the loader only checks that the code has a place in the priority order.
31. **We point, the biller fixes. Suggestions are for paperwork only: D04, D07, D08, and D09 for rounding mistakes** (user's decision). "Wrong modifier, must be U2" has one known answer, and so does rounding the verified minutes the payer's way. Fitting a claim to a limit, or changing the facts of the care, is not a fix. A claim billed at exactly the minutes rounded up is taken as a rounding mistake; any other excess is shown without a value.
32. **Every finding has a next step**, one fixed text per rule type, so a problem without a suggestion still helps. Never to fit the claim to a limit.
33. **A learned rule keeps the payer's remark, apart from `quote`.** The remark names the document to ask for (contract amendment 3), which we have not read. The loader checks it is on a supporting claim. Only the loader reads remarks, never a check.

34. **The model only says what it read; code builds the proposal.** It gives rules to add, rules to end, and requirements no type fits, each with a quote. Ids, denial codes and the result come from code. If part of a document fits no type, the rest is still proposed and the message says what is left out.
35. **The answer's JSON schema is generated from the rule types** (structured output), so a new type needs no prompt change. The same checks run on the answer as on YAML; a failed one is shown with the proposal, never repaired or asked again.
36. **Every rule the AI ends needs a quote too** (`RuleEnd.quote`). Otherwise a rule could be withdrawn with no evidence.
37. **The document is sent as a document block, apart from the instructions**, and current rules without their quotes or past claims. A hidden instruction could at worst lead to a wrong proposal, which a person sees. One evaluation case tries it.
38. **One model, `claude-sonnet-5-5` at high effort, no fallback model** (user's decision; Opus 5.5 is the alternative, both scores in `plan.md`). An evaluation must be about one known model. A refused or cut-off answer is an error, not half used.
39. **Examples in rule type descriptions match no payer's rules** (was `U2`, whole hours). The reader is given them, and the answer key must not reach it. The documents were known when the prompt was written, so the score is not from unseen documents; the prompt was not adjusted to results.
40. **The evaluation also has six invented documents** (`backend/config/reader_cases.yaml`): no change, new type needed, hidden instructions, a code new for the payer, a change by date received, and only part of it fits. No real document tests these.
41. **No `propose-payer-rule` skill.** It was left open until the AI part. The reader does that job, and a Claude Code skill would be a second way to propose rules, beside the checks, the evaluation and the approval screen. Writing a new rule type is a different task and stays under "only if time allows".
42. **A check can pass with a note the approver must see** (`no_gap`, `priority_known`). A gap may be intended and the place of a new code is unknown, so neither blocks; failing them would leave a proposal nobody could approve. The loader stays strict for YAML. `no_gap` counts the replacements for part of the claims together, so it misses a split with one half missing.
43. **Whole-number settings have an upper bound**: 3650 days, and 96 units (24 hours). A huge number in a document or an answer must not crash the checker.
44. **The biller edits five fields: units, modifier, authorization, frequency code, claim corrected.** Patient, payer, service and dates are the facts of the care. Accepting a suggestion is an edit, so there is one way to change a claim.
45. **Imported claims never change; edits are stored beside them** (`claim_edits`, one row per field) and applied before every check. Original values, undo and restart come for free. Undo restores the imported value.
46. **On an open claim, resolved findings and accepted suggestions are computed, not stored**: the claim is also checked without its edits, and the difference is shown.
47. **A correction must name a submitted claim for the same patient, payer, service and date.** That keeps the link honest, but does not stop a duplicate marked as a correction: naming the claim alone clears D05. If units, modifier and authorization are the same too, a note says so. Not blocked and not a finding: the correction may be in the visit, with the same values billed.
48. **No units suggestion once the biller changed the units.** A typed value is no evidence of a rounding mistake (34 edited to 33 would otherwise be offered 32). Decided in the service; the checker is unchanged.
49. **Rule texts and finding titles come from type and settings** (`rules/wording.py`), one entry per rule type.
50. **One service layer, requests one at a time.** All routes are `async` without waiting, so no locks. Claims and results stay in memory; every change re-checks everything (about 0.1 s).
51. **A submitted claim keeps what the biller saw**: its check result, the result without its edits, and the units left, as JSON in `submissions`. It is not checked again, also after a rule change, and the ledger takes the prediction shown, the same way as a past claim's outcome. The engine is unchanged.
52. **An edit is checked first, then saved.** The new state replaces the old one as a whole, so a failed check changes neither memory nor database.
53. **Approved rules live in a complete, gitignored copy beside the database** (`claims.rules/<n>`, n = approved proposals), never in `config/rules`, which is the answer key. A new folder is written and loaded by the normal loader first; saving the decision in SQLite is the one step that makes it the folder in use. So an approval is whole or did not happen, also after a crash. Once something is approved, later changes to the committed rules do not reach that database.
54. **An outdated proposal is refused, not rebuilt** (`up_to_date`): the AI read other rules, so what it proposed may no longer be right. Reject it and upload again.
55. **A decided proposal keeps what was shown**, as a submission does.
56. Removed with 65: notes for the approver on what no check can decide.
57. **The model call is the only place a request waits.** It gets immutable values and runs in a thread; before and after it, state is read again. The same text cannot be read twice at once.
58. **The same text is refused while it is a document or a proposal that was not rejected.** Rejecting is how one asks for a new reading.
59. **`proposed_by_ai` is not written to YAML**: a rule is AI-proposed if its document was uploaded. Who changed what is in the proposal. Uploaded documents are always bulletins.
60. **The demo is `--demo`** (user's decision: one command): own database, own copy of the rules with every payer back before its first bulletin, so both can be added. Summit keeps its rule learned from denials. `--reset` makes it again.
61. **The review page is for a simple demo: bulletin in, see the new policy, Approve or Deny** (user's decision). Code writes the sentences from the proposal and the rules the AI was given (`service/changes.py`, wording in `rules/wording.py`), never the AI. Below it the rules before and after, read-only: red ends, green is new, grey stays. The claims counted per kind of change are beside the bulletin.
62. **A part "stays" only if code can show it**: same requirement and code as one ended rule, no wider, starts the day after that rule's new last day, same end as it had. Anything else is shown as a change.
63. **Claims or days left without a rule are said on the page, and do not block**: a withdrawal can be real. Counted per kind of claim (weekday, weekend), so a missing half is seen, which `no_gap` (42, unchanged) misses.
64. **An outdated proposal, and one saved by an older version of the app, are described against the rules the AI was given** (`base_version`), not today's.
65. **Removed, future work** (user's decision): editing a proposal, questions about dates and values not in the quote (one was false: the quote began after the date), and a reason for denying. The approver compares the policy with the bulletin text beside it. A wrong proposal is denied, and the same bulletin can be added again.
66. **"This rule already exists" is said by code**, when the AI finds no change and the document has the source sentence of a rule the payer has. Otherwise the page says no rule change was found: the bulletin may not be about rules at all.

80. **The assistant gets functions, not services** (`Reads`): six lookups over nine functions that only read. There is no tool that changes anything, so no instruction in a document or message can make it. No SQL.
81. **Code counts, adds up and groups.** A search gives totals over all matching claims and lists 20. Where the model still added numbers up, the fix was to count more in code, not only to forbid it (`assistant_eval.md`).
82. **Sources and links are made by code**: sources from the lookups that ran, links only for ids that exist. The screen shows the answer as text, with list lines, bold and these links. No HTML or link of the model is rendered.
83. **The conversation lives in the browser and is sent each time**, text only. Earlier lookups are not kept, so each question looks things up again and sees the claims as they are now.
84. **Only the model call waits** (decision 57). Lookups run between calls where the changes run too, so each round reads one whole state. An edit between two rounds can show in the second; the answer may then mix both. Accepted for one biller.
85. **Same model as the reader, medium effort, no streaming, no fallback model.** The screen shows "Looking up…" meanwhile. Written by hand instead of the SDK's tool runner (beta), so that limits and the fake model stay simple. A hosted agent (Managed Agents) would keep the conversation and claims outside the app.
86. **That it offers no value the checker did not suggest is asked in the instructions, not enforced by code.** Checked by the evaluation, with traps. The checker's evidence contains numbers ("visits support 32") that a filter could not tell from advice.

87. **Screen wording and one accent color** (user's decision): the app is named Exchange4Health, the button says Predict (not Validate), the pending approval section shows only when something is pending, and the assistant button is a labelled glass pill at the bottom center. On Claims, the tabs sit right above the table, with the filters behind a button and Predict to their right. On Payers, the payer's name is the title and opens a menu of payers. Accent `#24b47e` on primary buttons, the open tab, the send button and the assistant icon, with white text on it (user's choice, over the better contrast of dark text).
88. **Reset demo resets the server too, without a restart** (user's decision): with `--demo`, the app is a shell that serves the current demo app, and `POST /api/demo/reset` swaps it for a fresh one. The button shows on Not submitted before Predict as well; on a server without `--demo` it gets 404 and resets only the tab.
