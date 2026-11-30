# Decisions

1. **Check before submission.** Preventing a denial beats fixing one, and the data supports it.
2. **Code decides claims, AI reads documents.** Exact, testable, no per-claim cost.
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

42. **The biller edits five fields: units, modifier, authorization, frequency code, claim corrected.** Patient, payer, service and dates are the facts of the care. Accepting a suggestion is an edit, so there is one way to change a claim.
43. **Imported claims never change; edits are stored beside them** (`claim_edits`, one row per field) and applied before every check. Original values, undo and restart come for free. Undo restores the imported value.
44. **Resolved findings and accepted suggestions are computed, not stored**: the claim is also checked without its edits, and the difference is shown.
45. **A correction must name a submitted claim for the same patient, payer, service and date.** Code 7 switches off the duplicate rule, so it cannot be a free way out of D05.
46. **No units suggestion once the biller changed the units.** A typed value is no evidence of a rounding mistake (34 edited to 33 would otherwise be offered 32). Decided in the service; the checker is unchanged.
47. **Rule texts and finding titles come from type and settings** (`rules/wording.py`), one entry per rule type.
48. **One service layer, requests one at a time.** All routes are `async` without waiting, so no locks. Claims and results stay in memory; every change re-checks everything (about 0.1 s).

Open: `propose-payer-rule` skill, when we build the AI part.
