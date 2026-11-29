# Domain

Source: `task/brief.md`, `../data/billing_basics.md`.

## Who
- **Payer:** pays for care (state programme, health plan).
- **Provider / agency:** employs caregivers, bills payers.
- **Caregiver:** visits the patient, clocks in and out.
- **Coordinator:** agency staff who schedule visits and can edit a visit by hand.
- **Aggregator:** the payer's system that accepts or rejects edited visits.

## Terms
- **EVV visit:** electronic proof of a visit. Only `verified` counts, not `manual_edit_pending` or `rejected`.
- **Claim:** request to be paid for one patient, one service, one day.
- **Unit:** 15 minutes.
- **Authorization:** the payer's prior approval for a patient and service, over dates, for a number of units.
- **Service codes:** T1019 personal care, T1005 respite, S5125 attendant care.
- **Modifier:** label on the service (U1, U2, U3). Not the frequency code.
- **Frequency code:** 1 = new claim, 7 = correction of `original_claim_id`.
- **Manual / bulletin:** the payer's rulebook / a later change to it from a date.

## How a claim works
1. Caregiver clocks in and out → EVV visit → verified or not.
2. A visit belongs to its clock-in date, even past midnight.
3. Same patient, service and day → minutes are added together.
4. Minutes become units using the payer's rounding.
5. The agency bills the claim, quoting an authorization.
6. The payer pays or denies the whole claim, with one code.
7. A paid claim uses authorization units, in submission order. A claim that needs more than is left is denied.
8. A new claim (1) for the same patient, service, date and payer as an earlier one is a duplicate, even if the first was denied.
9. A correction (7) is processed in its own right, never as a duplicate.
