# Assumptions

The assessors were not asked; we assume and document. Evidence is from past claims submitted before 2026-10-13, unless stated.

| # | Assumption | Evidence |
|---|---|---|
| 1 | The filing limit's last day is on time | supported: 6 paid on the last day, 0 paid the day after (6 denied) |
| 2 | Authorization start and end dates are included | supported: 34 paid on a start date, 17 on an end date |
| 3 | Same submission day: order by date of service, then claim ID | **untested**, files have no times |
| 4 | D10: Summit, service dates from 2026-07-01, units a multiple of 4, all agencies and services | supported by the **full** history, including the held-out part. The contract is not in the pack |
| 5 | D99 without a reason cannot be predicted | 61 such denials, remarks give no reason |
| 6 | Whole-hours claims are predicted D10, though some are coded D99 | 35 D10, 12 D99 (full history) |
| 7 | U1 on Northwind and Summit claims is ignored | no document mentions it, never denied D04 there (full history) |
| 8 | Corrections need no units given back | all 14 originals were denied |
| 9 | A denied claim is denied whole and uses no units | `billing_basics.md`: only paid claims draw down |
| 10 | `MM/DD/YYYY` for slash dates | US data; every value parses |
| 11 | Two corrections of one claim | not covered, does not occur |
| 12 | Merging to-check claims with history uses our predictions for the to-check ones. A wrong prediction can carry over: a claim wrongly predicted denied frees its authorized units for the next one. Editing a claim re-checks every open claim and lists the ones that changed | no other outcome available; the held-out score uses real outcomes, so it does not measure this |
| 13 | A claim with 0 units, or a visit that does not end after it starts, is unreadable and set aside | does not occur: units are 4 to 40, every visit ends after it starts |
| 14 | Harbor's agencies are all in-state, so no filing limit applies to them | the guide exempts in-state providers only; no Harbor claim was denied D03 in the older claims |
| 15 | A duplicate is any earlier claim for the same patient, service, date and payer, including a correction or one still open | `billing_basics.md`: "one already submitted"; all 17 older D05 denials are predicted |
| 16 | The priority between codes never seen together keeps the first guess | **untested**, see `backtest.md` |
| 17 | When exactly one authorization fits the claim, its number is the missing one | the claim's patient, service and date are taken as stated |
| 18 | Units exactly equal to the verified minutes rounded up are a rounding mistake | **untested**: nothing records why the units were chosen. The suggestion says to correct the visit instead if its time is wrong |
| 19 | New units change the billed amount at the same rate | data README: amount is units times a rate per service |
| 20 | A rule read from a document has the denial code the payer's rules of that type already have, or else the type's usual one | no payer document names a code. A person sees it before approving |
| 21 | A document that mentions requirements kept elsewhere (Summit 9.5) states no rule itself | the contract is not in the pack; the answer key has no such rule |
| 22 | A denial code new to a payer comes last in its priority order | **untested**: documents do not say and there are no past claims with it. The approver is told |
| 23 | A submitted claim keeps the submission date it was imported with, and counts for later claims with the prediction shown when it was submitted | data README: there is no "today"; the payer's answer is not known |
| 24 | A bulletin changes what an open claim needs, also one the biller already edited | a rule applies by date of service. Submitted claims keep what was shown |
| 25 | Bulletins are uploaded in the order the payer issued them; the approver checks this | **untested**: the app does not save the issue date. An older bulletin uploaded late, whose rule starts later than the current one, is not noticed |
| 26 | A newer bulletin replaces a rule from its own start date and does not rewrite dates already covered | both bulletins in the pack do this. Others (same or earlier start, cancelling a rule from its first day) cannot be approved |
| 40 | The assistant may show past outcomes and remarks, as the Claims page does | only the evaluation and tests hide held-out claims |
| 41 | There is no "today": the assistant does not say how many days are left | data README |

Results of the real engine on those 3,038 claims: `backtest.md`. The same 2,983 match as in the draft, and the Harbor D02 claim is now explained.
