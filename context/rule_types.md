# Rule types

Generated from `backend/src/claimcheck/engine/rule_types/` by `uv run rule-types`. Do not edit by hand.

A rule picks one type and fills in its settings. A setting not listed is an error.
Two rules of one type must not apply to the same claim on the same date of service.

## `verified_visit`

Denied when there is no verified visit for the patient, service and date of service.

Usual denial code: D01

No settings.

## `units_within_verified_time`

Denied when the units exceed the verified time that day, all verified visits added together and then rounded.
Not checked when there is no verified visit.

Usual denial code: D09

| Setting | Value | Meaning |
|---|---|---|
| `rounding` | `8_minute` or `whole_units` | `whole_units`: only complete 15-minute units count. `8_minute`: after the last full unit, 8 or more leftover minutes count as one more unit. |

## `auth_present`

Denied when the claim has no authorization number.

Usual denial code: D07

No settings.

## `auth_matches`

Denied when the authorization quoted is unknown, or is for another payer, patient, service or period.
Start and end dates are included. Not checked when the authorization number is missing.

Usual denial code: D08

No settings.

## `auth_units_remaining`

Denied when the units exceed what is left on the authorization, after earlier paid claims.
Not checked when the authorization is missing or does not match the claim.

Usual denial code: D02

No settings.

## `filing_limit`

Denied when the claim is submitted more than this many calendar days after the date of service.

Usual denial code: D03

| Setting | Value | Meaning |
|---|---|---|
| `days` | whole number from 1 to 3650 | Calendar days after the date of service. The last day is on time. |

## `modifier_required`

Denied when a claim for the service, on such a day, has no modifier or a different one.

Usual denial code: D04

| Setting | Value | Meaning |
|---|---|---|
| `service` | `T1019` or `T1005` or `S5125` | The service code the modifier applies to. |
| `modifier` | text | Two characters, upper case, e.g. `A1`. |
| `when` | `always` or `weekday` or `weekend` | Which dates of service: `weekend` is Saturday and Sunday. |

## `daily_max_units`

Denied when the units already paid for the patient that day, plus this claim, exceed the maximum.

Usual denial code: D06

| Setting | Value | Meaning |
|---|---|---|
| `max_units` | whole number from 1 to 96 | Units per patient per day, all services combined. |

## `no_duplicate`

Denied when a new claim matches one already submitted, paid or denied: same patient, service, date and payer.
A correction (frequency code 7) is never a duplicate.

Usual denial code: D05

No settings.

## `units_multiple_of`

Denied when the units are not a multiple of this number.

Usual denial code: D10

| Setting | Value | Meaning |
|---|---|---|
| `multiple` | whole number from 1 to 96 | In 15-minute units: half hours is 2. |
