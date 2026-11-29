# API contract

Agreed between frontend and backend. Change it here first, then in code.

JSON, prefix `/api`. Dates `YYYY-MM-DD`, money as a string (`"207.40"`), missing values `null`. Errors: 4xx with `{"error": {"code": "not_found", "message": "..."}}`.

## Shared shapes

**Claim row**
```json
{"id": "C019757", "agency_id": "AG004", "payer": {"id": "PY03", "name": "Summit Care Partners"},
 "patient_id": "PT0286", "service": "T1019", "service_date": "2026-09-03", "submitted_date": "2026-09-04",
 "units": 34, "amount": "207.40",
 "state": "open", "status": "suggested_fix", "codes": ["D09", "D10"], "predicted_code": "D10"}
```
- `state`: `open`, `submitted` (sent from this app, no payer answer), `paid`, `denied`.
- `status`, open and submitted claims only, else `null`: `suggested_fix`, `needs_review`, `ready`.
- `codes`: unresolved findings. For `denied`: the payer's one code. For `paid`: empty.
- `predicted_code`: one of `codes`, or `null`.

**Source**, one of:
```json
{"kind": "document", "document_id": "PY03_summit_provider_manual", "label": "Summit handbook 9.1",
 "quote": "units above verified time will be denied"}
```
```json
{"kind": "history", "label": "Learned from past denials", "claim_count": 47}
```

**Finding**
```json
{"id": "C019757-D09", "code": "D09", "title": "Units above verified time",
 "message": "Claim has 34 units. Verified visits support 32.", "resolved": false,
 "evidence": {"claim": "34 units", "record_label": "Visit", "record": "32 units (483 min)"},
 "rule_id": "PY03-D09-1", "source": {"kind": "document", "...": "..."}}
```

**Suggestion**
```json
{"id": "C019757-S1", "field": "units", "current": "34", "proposed": "32",
 "resolves": ["C019757-D09", "C019757-D10"], "state": "pending"}
```
`field`: `units`, `modifier`, `auth_id`. `state`: `pending`, `accepted`, `dismissed`.

**Rule**
```json
{"id": "PY02-D04-1", "type": "modifier_required", "text": "T1019 needs modifier U2",
 "denial_code": "D04", "settings": {"service": "T1019", "modifier": "U2", "when": "always"},
 "effective_from": null, "effective_to": "2026-08-31", "proposed_by_ai": false,
 "source": {"kind": "document", "...": "..."}}
```
Effective dates are dates of service, both inclusive. `null` = no limit.

## Claims

`GET /claims?state=open&status=&payer=&agency=&code=&q=&page=1&page_size=50`
```json
{"items": ["<claim row>"], "total": 546, "page": 1, "page_size": 50,
 "counts": {"open": 546, "submitted": 0, "paid": 0, "denied": 0}}
```
`q` matches the claim ID. `counts` follow every filter except `state` and `status`. Sorted by submitted date, then ID.

`GET /claims/{id}` → claim row plus:
```json
{"auth_id": "AUTH13792", "modifier": null, "frequency_code": 1, "original_claim_id": null,
 "findings": ["<finding>"], "suggestions": ["<suggestion>"],
 "visits": [{"id": "V003857", "clock_in": "2026-09-03T07:45", "clock_out": "2026-09-03T15:48", "status": "verified"}],
 "authorization": {"id": "AUTH13792", "start": "2026-09-01", "end": "2026-11-30", "units": 100, "units_left": 100},
 "outcome": null}
```
- `units_left`: before this claim.
- Accepted fixes stay visible: their findings have `resolved: true`.
- Past claims: `findings` and `suggestions` are empty, `outcome` is `{"status": "denied", "paid_amount": "0.00", "code": "D04", "remark": "..."}`.

`POST /claims/{id}/suggestions/{suggestion_id}` with `{"action": "accept"}` (or `dismiss`, `undo`). `accept` and `undo` re-check every open claim.
```json
{"claim": "<claim detail>", "also_changed": ["C020743"]}
```
409 if the claim is no longer open.

`POST /claims/{id}/submit` with `{"confirm_with_findings": false}` → claim detail, `state: "submitted"`. Simulated: nothing leaves the app, and it cannot be undone.
With unresolved findings and `confirm_with_findings: false` → 409 `has_findings`. The biller may submit anyway after a confirmation that names the findings.

## Payers and documents

`GET /payers` → `[{"id": "PY02", "name": "Harbor Medicaid Plan", "rule_count": 8, "pending_count": 1}]`

`GET /payers/{id}`
```json
{"id": "PY02", "name": "Harbor Medicaid Plan", "rule_set_version": 1,
 "rules": ["<rule>"],
 "documents": [{"id": "PY02_harbor_provider_manual", "kind": "manual", "title": "Provider Billing Guide, HCBS chapter (extract)", "rule_count": 8}]}
```
`GET /documents/{id}` → `{"id": "...", "payer_id": "PY02", "kind": "bulletin", "title": "...", "text": "<markdown>", "rules": ["<rule>"], "proposal_id": null}`

To highlight a source, find `source.quote` in `text` (exact match).

## Bulletins and proposals

`POST /bulletins` with `{"payer_id": "PY02", "title": "Provider Notice 2026-08", "text": "..."}` → 201 `{"proposal_id": "P1"}`. May take up to a minute: the AI reads it in this call.

`GET /proposals?status=pending` → `[{"id": "P1", "payer": {"id": "PY02", "name": "Harbor Medicaid Plan"}, "document_id": "...", "summary": "Weekend T1019 needs U3", "result": "rule_change"}]`

`GET /proposals/{id}`
```json
{"id": "P1", "payer": {"id": "PY02", "name": "Harbor Medicaid Plan"}, "status": "pending",
 "document": {"id": "PY02_harbor_bulletin_2026-08", "title": "Provider Notice 2026-08", "text": "<markdown>"},
 "result": "rule_change", "summary": "Weekend T1019 needs U3",
 "ends": ["<rule, with its new effective_to>"],
 "adds": ["<rule>"],
 "yaml_diff": "...",
 "checks": [{"name": "schema_valid", "ok": true, "message": null}, {"name": "quote_found", "ok": true, "message": null}],
 "affected": [{"claim_id": "C021287", "before": ["D02", "D04"], "after": ["D02"]}],
 "can_approve": true}
```
- `status`: `pending`, `approved`, `rejected`.
- `result`: `rule_change`; `no_change` (nothing to approve); `new_type_needed` (goes to a developer, `message` says why).
- `can_approve` is true only for a pending `rule_change` with every check ok.
- `affected`: open claims only.

`PUT /proposals/{id}` with `{"adds": [{"id": "...", "settings": {}, "effective_from": "2026-09-01"}]}` → proposal, with checks and affected claims redone.

`POST /proposals/{id}/decision` with `{"action": "approve"}` or `{"action": "reject", "reason": "..."}` → `{"proposal": "<proposal>", "rule_set_version": 2, "changed_claims": ["C021287"]}`. Approve re-checks every open claim. 409 if `can_approve` is false.
