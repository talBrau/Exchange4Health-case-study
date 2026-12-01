# Design

Clickable prototype from Claude Design: https://claude.ai/artifact/PPguqrhTDUXLbcqiVAQ3nv (private).
To see it: open `Home Care Claims Check.html` in a browser (no sign-in). The first artboard is the app.

`Main.dc.html` is the source of the chosen app. `ClaimOption*.dc.html` are earlier options; Main already combines B (drawer) and A (full view).

A reference, not a spec. Take the layout, flow and tokens. Change details freely. The files are not React and need Claude's runtime: rebuild, do not import.

## Keep
- Collapsible sidebar: Claims, Payers.
- Claims: tabs Not submitted / Paid / Denied, payer and code filters, plain table.
- Claim drawer: suggested fix on top, problems as an accordion (claim says / record says / source), submit at the bottom with a confirmation.
- Payers: pending approval on top, then a payer switch with Rules / Manuals and bulletins.
- A rule opens its document with the source sentence highlighted.
- ~~Bulletin review: document left, current vs. new right, affected claims below.~~ Replaced: before and after rules on top, bulletin and claim counts side by side below (`context/decisions.md` 61).
- Colors, spacing, radii from `ds/airtable/tokens.css`. Use Inter (the listed Haas fonts are not included). No Airtable name or branding.

## Less text
Drop helper sentences, repeated labels and secondary captions. Short labels over explanations.

## Change: conflicts with our rules
1. **AI mark on predictions** → remove. Code makes predictions. Mark only rules that AI proposed.
2. **Accept fix** only hides the problems → must update the claim and re-run the checker on all open claims.
3. **Approve** only adds a rule → must also end the rule it replaces.
4. **Edit** changes the rule's text → must edit its settings, then validate again.
5. **Summit sources are swapped** → D09 comes from the handbook (9.1), D10 from past denials.
6. **Summit D10 says T1019** → it covers all services.
7. **Undo after sending** → remove. Offer undo on an accepted fix.
8. **Affected claims** assumes U2 → U3 → show the real before and after from re-running the checker.
9. **Submit is blocked** while problems remain → allow it, after a confirmation that names them.

## Change: seen when rendered
- Drawer header: "Full view" wraps onto two lines, and the claim details wrap too. Keep each on one line.
- After accepting a fix the evidence disappears. Keep the findings visible, marked resolved, with undo.
- "Needs review" is a solid black badge and outweighs everything else. Use the same outlined style as the others.
- The pending bulletin sits above the payer switch but belongs to one payer. Fine, but show its payer clearly.
- Northwind's 8-minute rounding is listed as its own rule. It is a setting of the D09 rule: show one rule.
- Submit and the accept button are both primary black. Only one primary action at a time.

## Add: missing
- All denial codes in the filter (D01–D10, D99).
- Claim ID search, agency filter, paging. There are 546 open and 3,830 past claims.
- Paid and Denied rows open too, with the payer's code and remark.
- Review states: no rule change found; quote not in document (Approve disabled); needs a new rule type (goes to a developer).
- Validation result on the review: YAML valid, quote found.

Placeholders in `[brackets]` are replaced by real data from the API.

## If time gets tight
Build the drawer only. Skip the claim full view.
