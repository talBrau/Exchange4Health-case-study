# Assumptions

The assessors were not asked; we assume and document. Evidence is from past claims submitted before 2026-10-13, unless stated.

| # | Assumption | Evidence |
|---|---|---|
| 1 | The filing limit's last day is on time | supported: 6 paid on the last day, 0 paid the day after (6 denied) |
| 2 | Authorization start and end dates are included | supported: 34 paid on a start date, 17 on an end date |
| 4 | D10: Summit, service dates from 2026-07-01, units a multiple of 4, all agencies and services | supported by the **full** history, including the held-out part. The contract is not in the pack |
| 5 | D99 without a reason cannot be predicted | 61 such denials, remarks give no reason |
| 6 | Whole-hours claims are predicted D10, though some are coded D99 | 35 D10, 12 D99 (full history) |
| 7 | U1 on Northwind and Summit claims is ignored | no document mentions it, never denied D04 there (full history) |
| 8 | Corrections need no units given back | all 14 originals were denied |
| 9 | A denied claim is denied whole and uses no units | `billing_basics.md`: only paid claims draw down |
| 12 | Earlier open claims count with our prediction (for authorized units and duplicates). A wrong prediction can carry over to the next claim | no other outcome available. The held-out score uses real outcomes, so it does not measure this |
| 14 | Harbor's agencies are all in-state, so no filing limit applies to them | the guide exempts in-state providers only; no Harbor claim was denied D03 in the older claims |
| 15 | A duplicate is any earlier claim for the same patient, service, date and payer, including a correction or one still open | `billing_basics.md`: "one already submitted"; all 17 older D05 denials are predicted |
| 16 | The priority between codes never seen together keeps the first guess | **untested**, see `backtest.md` |
| 25 | Bulletins are uploaded in the order the payer issued them; the approver checks this | **untested**: the app does not save the issue date. An older bulletin uploaded late, whose rule starts later than the current one, is not noticed |
| 26 | A newer bulletin replaces a rule from its own start date and does not rewrite dates already covered | both bulletins in the pack do this. Others (same or earlier start, cancelling a rule from its first day) cannot be approved |

Scores: `backtest.md`.
