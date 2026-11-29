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
| 12 | Merging to-check claims with history uses our predictions for the to-check ones | no other outcome available |
| 13 | A claim with 0 units, or a visit that does not end after it starts, is unreadable and set aside | does not occur: units are 4 to 40, every visit ends after it starts |

Draft check, not the real engine: on those 3,038 claims, 2,983 of 3,038 paid/denied matched. Of the 55 mismatches, 54 are D99 without a reason. The other is one Harbor claim we call D02 but was paid, **unexplained**.
