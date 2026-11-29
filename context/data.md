# Data

Original files and their README: `../data/`.

| File | Rows | Notes |
|---|---|---|
| `claims_history.csv` | 3,862 | 3,830 after dropping 32 fully identical rows |
| `claims_to_check.csv` | 546 | no outcome columns |
| `evv_visits.csv` | 5,076 | clean formats |
| `authorizations.csv` | 780 | clean formats |

## Claim columns
`claim_id`, `agency_id`, `payer`, `patient_id`, `service_code`, `date_of_service`, `submitted_date`, `units`, `auth_id`, `modifier`, `frequency_code`, `original_claim_id`, `billed_amount`.
History only, loaded as `Outcome`: `status`, `paid_amount`, `denial_code`, `remark`.

## Messy values (claim files only)
- **Payer aliases** (compare in upper case):
  - PY01: `PY01`, `NORTHWIND HP`, `Northwind Health Plan`
  - PY02: `PY02`, `Harbor Medicaid`, `Harbor Medicaid Plan`
  - PY03: `PY03`, `SUMMIT CARE`, `Summit Care Partners`
- **Dates:** `YYYY-MM-DD` or `MM/DD/YYYY`
- **Service codes:** trailing spaces
- **Modifiers:** spaces and lower case; often empty
- **`auth_id`:** empty in 84 history rows and 9 to-check rows. This is a real problem to report (D07), not an import error.

## Traps
- History and to-check overlap: history submissions run to 2027-01-31, to-check start 2026-08-24. Merge by `submitted_date`.
- There is no "today". Judge each claim on its own dates.
- Frequency code 7 appears only in to-check: 14 claims, each correcting a different denied past claim.
- Claims and visits are not linked by ID. Match on patient + service + clock-in date.
