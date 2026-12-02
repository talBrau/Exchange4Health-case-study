# Rules

Sources: `../data/payers/`, `../data/denial_codes.md`, `../data/billing_basics.md`.

Code: `backend/src/claimcheck/engine/rule_types/`. Rules: `backend/config/rules/`. Settings of each type, generated from the code: `rule_types.md`. Results: `backtest.md`.

## Rule types

| Type | Code | Denied when | Needs |
|---|---|---|---|
| `verified_visit` | D01 | no verified visit that day | visits |
| `units_within_verified_time` | D09 | units > verified minutes after rounding | visits |
| `auth_present` | D07 | no authorization number | claim |
| `auth_matches` | D08 | wrong payer, patient, service or date | authorizations |
| `auth_units_remaining` | D02 | units > what is left | authorizations, ledger |
| `filing_limit` | D03 | submitted too late | claim |
| `modifier_required` | D04 | missing or wrong modifier | claim |
| `daily_max_units` | D06 | paid units that day + this claim > max | ledger |
| `no_duplicate` | D05 | new claim matching an earlier one | ledger |
| `units_multiple_of` | D10 | units not a multiple of n | claim |

If there is no verified visit, report D01 only, not D09 as well. If the authorization is missing or wrong, D02 is not checked.

## Per payer

| | PY01 Northwind | PY02 Harbor | PY03 Summit |
|---|---|---|---|
| D01, D02, D05, D07, D08 | yes | yes | yes |
| D09 rounding | 8-minute rule | whole units | whole units |
| D03 filing limit | 30 days; 45 for service dates from 2026-08-01 | none | 60 days |
| D04 modifier (T1019) | – | U2; from 2026-09-01 U3 on Sat/Sun, U2 on weekdays | – |
| D06 daily max | – | 32 units, all services | – |
| D10 whole hours | – | – | multiple of 4 from 2026-07-01 |

- **8-minute rule:** after the last full unit, 8+ leftover minutes count as one more unit.
- **D10** is in no document in the pack. It comes from denial remarks: "services must be billed in whole hours". 47 past denials, of which 35 are coded D10 and 12 D99. The rule is supported by the 41 of them (30 and 11) submitted before 2026-10-13.
- **D99:** 12 carry the whole-hours remark. The other 61 only say "contact payer" or "under review" and cannot be predicted.

## Dates
- A rule applies by **date of service**. Old dates keep the old rule.
- A bulletin that replaces a rule ends the old rule and adds the new one. Two conflicting rules active on one date → the loader fails. They conflict when they have the same type and one claim could fall under both (a weekday and a weekend modifier rule do not).

## Suggested fixes
We say why a claim will be denied and what to do. The biller decides, edits and submits; nothing is changed for them.

Every finding has a message (why) and a next step (what to do). An earlier claim may still be open, so messages that count one say "paid or expected to be paid", and never that it was submitted. Where the payer's rule or the records give the exact value, there is also a suggestion:
- D04: the modifier the rule requires, missing or wrong
- D07, D08: the authorization that covers the claim, if exactly one does
- D09: the units the payer's rounding supports, for a rounding mistake only

A suggestion corrects paperwork. It never fits a claim to a limit or changes the facts of the care: minutes, service, date, patient.

**D09, rounding only.** Turning the verified minutes into units by the payer's rounding is paperwork: the minutes do not change. A value is given only when the billed units are exactly the minutes rounded up (C020537: 122 min, 9 billed, 8 supported), every visit that day is verified, and at least 1 unit is supported. Anything else over has no value: the visit may be what is wrong. C019757 (483 min) has 34 billed, 33 when rounded up, so it is shown with evidence and a next step only. A units value may clear D10 as a side effect.

What a suggestion resolves is found by checking the claim again with the value changed. Not offered if it adds a finding or resolves none.

## Finding messages
Generic template in the rule type, filled from YAML and the claim. Each finding carries its rule, so the biller sees the source quote. D10 has no document: its source is the payer's remark on past denials and those claims. Show it as "Learned from past denials", not as a quote.

## Versions
One file per version, each a complete rule set: `config/rules/<payer>/v<n>.yaml`. `payer.yaml` beside it holds the documents, the priority order and, optionally, `active_version` (default: the latest).
- v1: the manual only.
- v2: after the bulletin (Northwind, Harbor). Summit has no bulletin: its v2 adds D10, whose source is past claims.

**Answer key for the AI reader.** The handwritten versions are what it is compared with:
- Given a manual and no rules, it should produce v1. Includes proposing no filing limit for Harbor.
- Given v1 and the bulletin, it should produce v2: same rules ended, same rules added.
- Summit v2 is not a test of reading: no document has D10. Its handbook should give v1 and nothing more.

Compared in two ways: by type, settings and dates (not rule ids or wording of quotes), and by running both rule sets on all claims and listing the claims whose findings differ. The AI is given `rule_types.md` and never sees our rules for the same document. `uv run evaluate-reader`, from `backend/`. It also reads six invented documents, see `decisions.md` 40.

## How a rule changes
1. A document is added.
2. AI proposes YAML using existing rule types, with an exact quote.
3. Code validates the YAML and that the quote is in the document.
4. Code shows which open claims would change.
5. A person approves or rejects. Approval creates a new rule set version.
6. No rule type fits → a developer writes one. Later: an agent opens the PR.
