# API contract

Agreed between frontend and backend. Change it here first, then in code.

JSON, prefix `/api`. Dates `YYYY-MM-DD`, money as a string (`"207.40"`), missing values `null`. Errors: 4xx with `{"error": {"code": "not_found", "message": "..."}}`. Unreadable input is always 422 `invalid_request`.

## Shared shapes

**Claim row**
```json
{"id": "C020537", "agency_id": "AG009", "payer": {"id": "PY03", "name": "Summit Care Partners"},
 "patient_id": "PT0161", "service": "T1005", "service_date": "2026-10-16", "submitted_date": "2026-11-05",
 "units": 9, "amount": "43.20",
 "state": "open", "status": "suggested_fix", "codes": ["D09", "D07", "D10"], "predicted_code": "D07"}
```
- `state`: `open`, `submitted` (sent from this app, no payer answer), `paid`, `denied`.
- `status`, open and submitted claims only, else `null`: `suggested_fix` (a suggestion is pending), `needs_review`, `ready`.
- `codes`: unresolved findings. For `denied`: the payer's one code. For `paid`: empty.
- `predicted_code`: one of `codes`, or `null`. Always `null` for `paid` and `denied`.

**Source**, one of:
```json
{"kind": "document", "document_id": "PY03_summit_provider_manual", "label": "Network Provider Handbook (extract)",
 "quote": "units above verified time will be denied"}
```
```json
{"kind": "history", "label": "Learned from past denials", "claim_count": 41,
 "remark": "Contract amendment 3: services must be billed in whole hours"}
```
- `label` is the document's title. `quote` is in its `text`, character for character (markdown included).
- `remark` is what the payer wrote on **some** of the `claim_count` denials (24 of the 41; the other 17 word it differently). Show it as an example, not as what they all say. May be `null`.

**Finding**
```json
{"id": "C019757-PY03-D09-1", "code": "D09", "title": "Units above verified time",
 "message": "Claim has 34 units. Verified visits support 32.",
 "next_step": "Check the visit record and how its minutes were rounded to units. If the visit is ...", "resolved": false,
 "evidence": {"claim": "34 units", "record_label": "Visit", "record": "32 units (483 min)"},
 "rule_id": "PY03-D09-1", "source": {"kind": "document", "...": "..."}}
```
`title` depends on the rule's type only. C019757 has no suggestion: only a rounding mistake gets a units value.

**Suggestion**
```json
{"id": "C020537-units", "field": "units", "current": "9", "proposed": "8",
 "reason": "122 minutes is 8 full units and 2 minutes left over, which this payer does not count. ...",
 "resolves": ["C020537-PY03-D09-1", "C020537-PY03-D10-1"], "state": "pending"}
```
`field`: `units`, `modifier`, `auth_id`. `current`: `null` when the field is empty. `state`: `pending`, `accepted`, `dismissed`.

**Edit**, one per field that differs from what was imported:
```json
{"field": "units", "original": "9", "current": "8"}
```
`field`: `units`, `modifier`, `auth_id`, `frequency_code`, `original_claim_id`. Values are strings, or `null` when empty.

**Rule**
```json
{"id": "PY02-D04-1", "type": "modifier_required", "text": "T1019 needs modifier U2",
 "denial_code": "D04", "settings": {"service": "T1019", "modifier": "U2", "when": "always"},
 "effective_from": null, "effective_to": "2026-08-31", "proposed_by_ai": false,
 "source": {"kind": "document", "...": "..."}}
```
Effective dates are dates of service, both inclusive. `null` = no limit. `text` is written by code from the type and settings. `proposed_by_ai`: read by the AI from an uploaded document and approved by a person.

## Claims

`GET /claims?state=open&status=&payer=&agency=&code=&q=&page=1&page_size=50`
```json
{"items": ["<claim row>"], "total": 546, "page": 1, "page_size": 50,
 "counts": {"open": 546, "submitted": 0, "paid": 0, "denied": 0}}
```
`q` matches the claim ID. `counts` follow every filter except `state` and `status`. Sorted by submitted date, then ID.

`GET /agencies` → `["AG001", "AG002"]`: every agency that has a claim.

`GET /claims/{id}` → claim row plus:
```json
{"auth_id": null, "modifier": null, "frequency_code": 1, "original_claim_id": null,
 "edits": ["<edit>"], "note": null, "findings": ["<finding>"], "suggestions": ["<suggestion>"],
 "visits": [{"id": "V003857", "clock_in": "2026-09-03T07:45", "clock_out": "2026-09-03T15:48", "status": "verified"}],
 "authorization": {"id": "AUTH13792", "start": "2026-09-01", "end": "2026-11-30", "units": 100, "units_left": 100},
 "outcome": null}
```
- `note`: text on a correction with the same units, modifier and authorization as the claim it corrects, else `null`. Not a finding: no effect on status or prediction. Always `null` on past claims.
- `authorization`: the one the claim quotes, if it exists. `units_left`: before this claim, counting earlier claims paid or predicted paid.
- On an edited claim, findings the edits cleared stay visible with `resolved: true`.
- Past claims: `findings`, `suggestions` and `edits` are empty, `outcome` is `{"status": "denied", "paid_amount": "0.00", "code": "D04", "remark": "..."}`.

`PATCH /claims/{id}`: the biller's edit. Any of:
```json
{"units": 8, "modifier": "U2", "auth_id": "AUTH12126", "frequency_code": 7, "original_claim_id": "C000162"}
```
→ re-checks every open claim and answers
```json
{"claim": "<claim detail>", "also_changed": ["C020743"]}
```
- `also_changed`: other open claims whose findings or suggestions changed.
- Only these fields: patient, payer, service and dates are the facts of the care. The amount follows the units, at the imported rate. `null` empties `modifier`, `auth_id` or `original_claim_id`.
- Imported values are kept. Undo an edit = send the original value; the edit then disappears.
- 422 `invalid_request`: unknown field or unreadable value, units above 96 (24 hours), an id longer than 32 characters. 422 `invalid_edit`: a correction (code 7) must name a claim for the same patient, payer, service and date that was already submitted, and a new claim (code 1) must name none. An unknown authorization is accepted and gets a finding.
- 409 `not_open`.

`POST /claims/{id}/suggestions/{suggestion_id}` with `{"action": "accept"}` (or `dismiss`, `undo`) → same answer as an edit.
- `accept` is an edit of that one field. `undo` of an accepted one restores the imported value. Both re-check.
- `dismiss` hides the proposal and changes no claim; its findings stay. `undo` makes it pending again.
- A units value is only offered while the units are as imported: units the biller typed are no rounding mistake.
- An edit by hand to the proposed value shows as accepted. A suggestion that only came up after another edit shows under `edits` once accepted; undo it there.
- 409 `not_open`, or `wrong_state` (e.g. `undo` of a pending one). 404 when the claim no longer has it.

`POST /claims/{id}/submit` with `{"confirm_with_findings": false}` → claim detail, `state: "submitted"`. Simulated: nothing leaves the app, and it cannot be undone.
With unresolved findings and `confirm_with_findings: false` → 409 `has_findings`. The biller may submit anyway after a confirmation that names the findings. 409 `not_open` if already submitted or past. A submitted claim keeps what the biller saw: findings, suggestions, codes, predicted code and `units_left` no longer change. It keeps counting for later claims, with that prediction.

Edits, dismissals and submissions survive a restart and a new `ingest`.

## Payers and documents

`GET /payers` → `[{"id": "PY02", "name": "Harbor Medicaid Plan", "rule_count": 8, "pending_count": 1}]`

`GET /payers/{id}`
```json
{"id": "PY02", "name": "Harbor Medicaid Plan", "rule_set_version": 2,
 "rules": ["<rule>"],
 "documents": [{"id": "PY02_harbor_provider_manual", "kind": "manual", "title": "Provider Billing Guide, HCBS chapter (extract)", "rule_count": 8, "proposal": null}],
 "history": [{"version": 2, "adds": ["<rule>"], "ends": ["<rule>"], "approval": {"proposal_id": "PY02_5f0c21ab-proposal", "at": "2026-12-01T10:15:00+00:00"}}]}
```
- `documents`: also the uploaded ones. `proposal`: `{"id", "status", "result"}`, or `null` for the documents the app came with.
- `history`: newest first, up to the version in use. `adds` and `ends`: compared with the version before. `approval`: `null` for a version written by hand.

`GET /documents/{id}` → `{"id": "...", "payer_id": "PY02", "kind": "bulletin", "title": "...", "text": "<markdown>", "rules": ["<rule>"], "proposal": null}`

To highlight a source, find `source.quote` in `text` (exact match).

`pending_count`: proposals waiting for a decision, whatever their result.

## Bulletins and proposals

`POST /bulletins` with `{"payer_id": "PY02", "title": "Provider Notice 2026-08", "text": "..."}` → 201 `{"proposal_id": "PY02_5f0c21ab-proposal"}`. The AI reads it in this call, up to a few minutes. Other calls work meanwhile. Any error: nothing is stored.
- Title 1 to 120 characters, one line. Text not empty, at most 50,000 characters, no control characters. Windows line ends become `\n`. Ids are generated.
- 404 unknown payer. 422 `invalid_request`.
- 409 `duplicate`: this payer's documents, or a proposal that was not rejected, have the same text; the message says which. 409 `being_read`: the same text is being read now.
- 503 `no_key`, 502 `refused` / `cut_off` / `unavailable` / `unreadable_answer`, 504 `timeout`. The message says what to do.

`GET /proposals?status=pending` → `[{"id": "...", "payer": {"id": "PY02", "name": "Harbor Medicaid Plan"}, "document_id": "...", "title": "Provider Notice 2026-08", "summary": "Ends: T1019 needs modifier U2. Adds: ...", "result": "rule_change", "status": "pending"}]`. `status` empty = all. `summary` is written by code from the rules.

`GET /proposals/{id}`
```json
{"id": "PY02_5f0c21ab-proposal", "payer": {"id": "PY02", "name": "Harbor Medicaid Plan"}, "status": "pending",
 "document": {"id": "PY02_5f0c21ab", "title": "Provider Notice 2026-08", "text": "<markdown>"},
 "result": "rule_change", "summary": "...", "message": null,
 "changes": [{"parts": [{"rule_id": "PY02-D04-3", "kind": "new", "text": "T1019 on weekends needs U3.",
                         "effective_from": "2026-09-01", "effective_to": null},
                        {"rule_id": "PY02-D04-2", "kind": "stays", "text": "U2 stays on weekdays.",
                         "effective_from": "2026-09-01", "effective_to": null}],
              "one_date": true, "effective_from": "2026-09-01", "gaps": []}],
 "existing": [],
 "ends": [{"id": "PY02-D04-1", "denial_code": "D04", "settings": {"service": "T1019", "modifier": "U2", "when": "always"},
           "effective_from": null, "effective_to": "2026-08-31", "quote": "..."}],
 "adds": ["<same as ends>"],
 "checks": [{"name": "schema_valid", "ok": true, "message": null}],
 "affected": [{"claim_id": "C021287", "before": ["D02", "D04"], "after": ["D02"], "fix_before": ["modifier U2"], "fix_after": []}],
 "can_approve": true, "decision": null}
```
- `result`: `rule_change`; `no_change` (nothing to approve); `new_type_needed` (goes to a developer). `message`: what fits no rule type. Also possible on a `rule_change`: show it before approval. `quotes`: every source text of the proposal, also of what fits no rule type, to mark in the document.
- `changes`: the proposal as a person reads it, written by code. One per subject: ended rules with the added rules of the same type and overlapping settings. Every rule is in exactly one.
  - `parts`: one sentence each. `kind`: `new`; `stays` (code can show that nothing changes for these claims: same requirement and code as one ended rule, no wider, starts the day after its new last day, same end as it had); `ended` (withdrawn, or a replaced rule whose dates do not line up; `effective_to` is its last day).
  - `one_date`: the ended rules stop the day before all added rules start, so `effective_from` is the one date (`null`: always). If not, use each part's dates.
  - `gaps`: claims or days an ended rule covered and no rule covers any more, as sentences. Must be shown. Never block: it can be meant. Nothing here for a rule ended without a replacement, which its sentence says.
- `ends`, `adds`: the rules it ends (with their new last day) and adds. `quote`: the text the rule comes from; `null` for a rule learned from denials.
- `existing`: on a `no_change`, the rules the payer already has whose source sentence is in this document, as sentences. Empty: none found.
- `checks`: `schema_valid`, `quote_found`, `no_conflict`, `up_to_date` (the rules are still the ones the AI was given), and `no_gap` and `priority_known`, which never fail but may have a message that must be shown (`gaps` says all `no_gap` does, and more).
- `affected`: open claims whose codes or suggested fixes would change, biller edits included. Submitted claims never change. `null` when it cannot be computed (`schema_valid`, `no_conflict` or `up_to_date` failed). Computing it changes nothing.
- `can_approve`: a pending `rule_change` with every check ok.
- `decision`: `{"at": "...", "rule_set_version": 2}`. A decided proposal keeps what was shown when it was decided.

`POST /proposals/{id}/decision` with `{"action": "approve"}` or `{"action": "reject"}` → `{"proposal": "<proposal>", "rule_set_version": 2, "changed_claims": ["C021287"]}`.
- Approve checks again against the rules in use now, writes the new version, and re-checks every open claim. Any failure → 500 `approve_failed` and nothing changed.
- 409 `cannot_approve`, with the reasons; 409 `decided`: decisions are final.
- `up_to_date` failed: another proposal for the payer was approved since. Deny it and upload the document again.
- Reject (“Deny” on the screen) changes no rule. The same text can then be uploaded again. It also closes a `no_change` or `new_type_needed`.

## Demo

`POST /demo/reset` → 204: `demo.db` and `demo.rules/` back to the start of `--demo --reset`, served at once. Only with `--demo`; otherwise 404 `not_found`.

## Assistant

`POST /assistant` with
```json
{"messages": [{"role": "user", "text": "Why would C020691 be denied?"}], "claim_id": "C020691"}
```
→
```json
{"text": "C020691 is predicted denied (D04): ...",
 "sources": [{"kind": "claim", "id": "C020691", "label": "C020691", "payer_id": "PY02", "document_id": null},
             {"kind": "rule", "id": "PY02-D04-2", "label": "PY02-D04-2", "payer_id": "PY02", "document_id": "PY02_harbor_bulletin_2026-08"},
             {"kind": "search", "id": "state=open, code=D04", "label": "2 claims: state=open, code=D04", "payer_id": null, "document_id": null}],
 "links": ["<same shape: the claims, rules, documents and proposals the text names>"]}
```
- Read-only: it can look things up and nothing else. Nothing is stored; the browser sends the conversation each time.
- `messages`: user and assistant in turn, from user to user, at most 20, each at most 8,000 characters. `claim_id`: the claim open on the screen, or `null`.
- `sources`: what it looked at for this answer. `links`: only ids that exist. Both are made by code, not by the model. `kind`: `claim`, `rule`, `document`, `proposal`, `authorization`, `search` (the last two have no page, so no link). `document_id`: the document a rule or proposal comes from.
- `text` is plain text. Show it as text: "- " starts a list item, nothing else is markup.
- Other calls work while it answers. One answer takes at most about 2 minutes.
- 503 `no_key`, 502 `refused` / `cut_off` / `unavailable`, 504 `timeout`. 422 `invalid_request`.
