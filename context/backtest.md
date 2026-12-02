# Backtest

`uv run backtest` (from `backend/`) on the 3,038 past claims submitted before 2026-10-13, with the latest rule sets.
Claims from that day on were held out, then scored once on 2026-12-02: see **Held-out run** at the end. A test fails if the tables here are out of date.

**In short**
- Paid/denied right: 2,983 of 3,038 (98.2%). Saying "paid" every time scores 73.6%.
- 747 of 748 flags were right. All 747 denials that state a reason were caught; the 54 missed ones do not.
- Right code on 736 of 747. The other 11 are whole-hours denials the payer coded D99.
- With version 1 rules (manuals only, no D10) 2,920 of 3,038 are right.

These claims were also used to settle the priority order and to find D10, so this is not an unbiased score. The held-out run is closer to one.

## Per payer

| Payer | Claims | Paid/denied right | Flags right | Denials caught | D99 without a reason | Caught, without those | Code right, of denials caught |
| --- | --- | --- | --- | --- | --- | --- | --- |
| PY01 | 1114 | 1095/1114 (98.3%) | 287/287 (100.0%) | 287/306 (93.8%) | 19 | 287/287 (100.0%) | 287/287 (100.0%) |
| PY02 | 1093 | 1071/1093 (98.0%) | 263/264 (99.6%) | 263/284 (92.6%) | 21 | 263/263 (100.0%) | 263/263 (100.0%) |
| PY03 | 831 | 817/831 (98.3%) | 197/197 (100.0%) | 197/211 (93.4%) | 14 | 197/197 (100.0%) | 186/197 (94.4%) |
| All | 3038 | 2983/3038 (98.2%) | 747/748 (99.9%) | 747/801 (93.3%) | 54 | 747/747 (100.0%) | 736/747 (98.5%) |

## Per code

| Code | Denied with it | Caught | With the right code | We predicted it | Of those, denied |
| --- | --- | --- | --- | --- | --- |
| D01 | 150 | 150 | 150 | 150 | 150 |
| D02 | 42 | 42 | 42 | 43 | 42 |
| D03 | 118 | 118 | 118 | 118 | 118 |
| D04 | 27 | 27 | 27 | 27 | 27 |
| D05 | 17 | 17 | 17 | 17 | 17 |
| D06 | 59 | 59 | 59 | 59 | 59 |
| D07 | 61 | 61 | 61 | 61 | 61 |
| D08 | 53 | 53 | 53 | 53 | 53 |
| D09 | 179 | 179 | 179 | 179 | 179 |
| D10 | 30 | 30 | 30 | 41 | 41 |
| D99 with a reason | 11 | 11 | 0 | 0 | 0 |
| D99 without a reason | 54 | 0 | 0 | 0 | 0 |

## Mismatch groups

| Payer | We said | Payer said | Remark | Claims | Examples |
| --- | --- | --- | --- | --- | --- |
| PY02 | paid | D99 | Denied - contact payer | 12 | C001094, C001155, C003278 … |
| PY01 | paid | D99 | Denied - contact payer | 11 | C000105, C001044, C006470 … |
| PY02 | paid | D99 | Under review - see payer correspondence | 9 | C000948, C001437, C006068 … |
| PY03 | paid | D99 | Under review - see payer correspondence | 9 | C003418, C007695, C008436 … |
| PY01 | paid | D99 | Under review - see payer correspondence | 8 | C002729, C005696, C007272 … |
| PY03 | D10 | D99 | Contract amendment 3: services must be billed in whole hours | 8 | C001113, C002910, C005597 … |
| PY03 | paid | D99 | Denied - contact payer | 5 | C006956, C007753, C008504 … |
| PY03 | D10 | D99 | Units not billable per amendment 3 (hourly increments) | 3 | C003828, C007278, C018067 |
| PY02 | D02 | paid |  | 1 | C012372 |

Why:

1. **We said paid, denied D99 without a reason (54).** "Denied - contact payer" or "Under review". They break no known rule, and the rate does not differ by payer (1.7 to 1.9%), service, weekday, month, units or agency beyond chance (chi-square 13.6 on 11 degrees of freedom for agency, the largest spread). Nothing to learn a rule from. Reported, not predicted.
2. **We said D10, denied D99 (11, Summit).** The remark is the whole-hours one, so the flag and its reason are right and only the code differs. Agency, service, month, weekday and units do not cleanly separate the D99-coded ones. Left as D10.
3. **We said D02, paid (1, Harbor, C012372).** Its authorization has 28 units. Submitted before it: C021301 (8 units, **open**) and C017994 (14, paid). We find nothing wrong with C021301, so we predict paid and 8 + 14 leaves 6, less than the 8 billed. If it was really denied, 14 are left and the payment fits. We cannot know: its outcome is not in the pack. A consequence of counting open claims with our prediction, not a wrong rule. Leaving open claims out fixes this one and breaks two correct D02s (C001931, C011708), so they stay in.

## Priority order

First guess, the same for everyone: visit, authorization, units, modifier, then the limits: `D01 D07 D08 D09 D10 D04 D05 D06 D02 D03`. Changed only where the claims say so:

- **Northwind:** D09 before D07 and D08 (6 claims, none the other way).
- **Harbor:** D09 before D07 (2 claims, none the other way). D08 stays next to D07; no claim shows D08 with D09.
- **Summit:** D10 before D09 (9 claims, and 3 more coded D99 with the whole-hours remark). D07 and D08 stay before D09 (3 + 2 claims).

With the first guess, 17 claims get the wrong code (6, 2 and 9). With these orders none does, apart from the 11 above. In the table below no pair ever goes both ways. Pairs that never occur together keep the first guess: they are **not** supported by data.

## Which code is reported when several apply

| Payer | Reported | Over | Claims | The other way round |
| --- | --- | --- | --- | --- |
| PY01 | D01 | D03 | 3 | 0 |
| PY01 | D01 | D07 | 2 | 0 |
| PY01 | D01 | D08 | 2 | 0 |
| PY01 | D02 | D03 | 3 | 0 |
| PY01 | D07 | D03 | 3 | 0 |
| PY01 | D08 | D03 | 2 | 0 |
| PY01 | D09 | D02 | 1 | 0 |
| PY01 | D09 | D03 | 5 | 0 |
| PY01 | D09 | D07 | 2 | 0 |
| PY01 | D09 | D08 | 4 | 0 |
| PY02 | D01 | D04 | 1 | 0 |
| PY02 | D01 | D06 | 4 | 0 |
| PY02 | D01 | D07 | 2 | 0 |
| PY02 | D01 | D08 | 1 | 0 |
| PY02 | D04 | D06 | 2 | 0 |
| PY02 | D05 | D06 | 2 | 0 |
| PY02 | D06 | D02 | 1 | 0 |
| PY02 | D07 | D06 | 3 | 0 |
| PY02 | D08 | D06 | 1 | 0 |
| PY02 | D09 | D02 | 2 | 0 |
| PY02 | D09 | D04 | 2 | 0 |
| PY02 | D09 | D06 | 7 | 0 |
| PY02 | D09 | D07 | 2 | 0 |
| PY03 | D01 | D02 | 2 | 0 |
| PY03 | D01 | D03 | 1 | 0 |
| PY03 | D01 | D10 | 2 | 0 |
| PY03 | D02 | D03 | 3 | 0 |
| PY03 | D07 | D03 | 1 | 0 |
| PY03 | D07 | D09 | 3 | 0 |
| PY03 | D07 | D10 | 2 | 0 |
| PY03 | D08 | D09 | 2 | 0 |
| PY03 | D09 | D02 | 1 | 0 |
| PY03 | D09 | D03 | 2 | 0 |
| PY03 | D10 | D02 | 1 | 0 |
| PY03 | D10 | D05 | 1 | 0 |
| PY03 | D10 | D09 | 9 | 0 |

## Held-out run

`uv run backtest --score-held-out`, run once on 2026-12-02 on the 792 past claims submitted from 2026-10-13, with rule sets PY01 v2, PY02 v2, PY03 v2. Nothing was changed after it.

**In short**
- Paid/denied right: 785 of 792 (99.1%). Saying "paid" every time scores 62.4%.
- 291 of 291 flags were right: no false alarms. All 291 denials that state a reason were caught; the 7 missed ones are D99 with no reason.
- Right code on 289 of 291. C021464: we said D05 (duplicate), the payer said D03 (filed late); both applied. C013827: we said D10, the payer coded the same whole-hours reason as D99.
- A bit better than on the older claims (98.2%). These had fewer D99 without a reason. 792 claims is still a small sample.

### Right and wrong, in plain words

"Denied" means the checker found a problem. Older claims for comparison.

| | Held-out (792) | Older (3,038) |
| --- | --- | --- |
| Said denied, was denied (caught) | 291 | 747 |
| Said denied, was paid (false alarm) | **0** | 1 |
| Said paid, was denied (missed) | **7**, all D99 with no reason | 54, all D99 with no reason |
| Said paid, was paid | 494 | 2,236 |
| Of the flags, how many were right (precision) | 100% | 99.9% |
| Of the denials, how many we caught (recall) | 97.7% | 93.3% |
| Right denial code, of those caught | 289 of 291 | 736 of 747 |

Here every earlier claim counts with its real outcome. For the claims to check, earlier open claims count with our prediction (assumption 12), so one wrong prediction can change the next one.

### Per payer

| Payer | Claims | Paid/denied right | Flags right | Denials caught | D99 without a reason | Caught, without those | Code right, of denials caught |
| --- | --- | --- | --- | --- | --- | --- | --- |
| PY01 | 296 | 292/296 (98.6%) | 138/138 (100.0%) | 138/142 (97.2%) | 4 | 138/138 (100.0%) | 137/138 (99.3%) |
| PY02 | 292 | 289/292 (99.0%) | 80/80 (100.0%) | 80/83 (96.4%) | 3 | 80/80 (100.0%) | 80/80 (100.0%) |
| PY03 | 204 | 204/204 (100.0%) | 73/73 (100.0%) | 73/73 (100.0%) | 0 | 73/73 (100.0%) | 72/73 (98.6%) |
| All | 792 | 785/792 (99.1%) | 291/291 (100.0%) | 291/298 (97.7%) | 7 | 291/291 (100.0%) | 289/291 (99.3%) |

### Per code

| Code | Denied with it | Caught | With the right code | We predicted it | Of those, denied |
| --- | --- | --- | --- | --- | --- |
| D01 | 31 | 31 | 31 | 31 | 31 |
| D02 | 23 | 23 | 23 | 23 | 23 |
| D03 | 100 | 100 | 99 | 99 | 99 |
| D04 | 10 | 10 | 10 | 10 | 10 |
| D05 | 10 | 10 | 10 | 11 | 11 |
| D06 | 20 | 20 | 20 | 20 | 20 |
| D07 | 14 | 14 | 14 | 14 | 14 |
| D08 | 17 | 17 | 17 | 17 | 17 |
| D09 | 60 | 60 | 60 | 60 | 60 |
| D10 | 5 | 5 | 5 | 6 | 6 |
| D99 with a reason | 1 | 1 | 0 | 0 | 0 |
| D99 without a reason | 7 | 0 | 0 | 0 | 0 |

### Mismatch groups

| Payer | We said | Payer said | Remark | Claims | Examples |
| --- | --- | --- | --- | --- | --- |
| PY01 | paid | D99 | Denied - contact payer | 3 | C004121, C005113, C013491 |
| PY02 | paid | D99 | Under review - see payer correspondence | 2 | C010183, C017552 |
| PY01 | D05 | D03 | Claim received after timely filing limit | 1 | C021464 |
| PY01 | paid | D99 | Under review - see payer correspondence | 1 | C018128 |
| PY02 | paid | D99 | Denied - contact payer | 1 | C018204 |
| PY03 | D10 | D99 | Units not billable per amendment 3 (hourly increments) | 1 | C013827 |
