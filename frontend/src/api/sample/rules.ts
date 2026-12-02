import type { Rule, Source } from "../types";

// Sample rule sets. Quotes are copied exactly from the documents in data/payers.

const doc = (document_id: string, label: string, quote: string): Source => ({ kind: "document", document_id, label, quote });

const NW = "PY01_northwind_provider_manual";
const NW_B = "PY01_northwind_bulletin_2026-07";
const HB = "PY02_harbor_provider_manual";
const HB_B = "PY02_harbor_bulletin_2026-08";
const SM = "PY03_summit_provider_manual";

function rule(r: Partial<Rule> & Pick<Rule, "id" | "type" | "text" | "denial_code" | "source">): Rule {
  return { settings: {}, effective_from: null, effective_to: null, proposed_by_ai: false, ...r };
}

const nwAuth = doc(NW, "Northwind manual 4.5", "Every claim must carry the Northwind prior authorization number covering the member, service and date of service.");
const hbAuth = doc(HB, "Harbor guide, Authorizations", "Claims must reference the member's current Harbor authorization for the service billed.");

export const rules: Rule[] = [
  // PY01
  rule({ id: "PY01-D01-1", type: "verified_visit", denial_code: "D01", text: "Verified visit on the date of service",
    source: doc(NW, "Northwind manual 4.2", "must be supported by a verified EVV record for the member, service and date of service") }),
  rule({ id: "PY01-D09-1", type: "units_within_verified_time", denial_code: "D09", text: "Units within verified time, 8-minute rule",
    settings: { rounding: "8_minute" },
    source: doc(NW, "Northwind manual 4.3", "Units billed above what the verified EVV time supports will be denied.") }),
  rule({ id: "PY01-D07-1", type: "auth_present", denial_code: "D07", text: "Authorization number on every claim", source: nwAuth }),
  rule({ id: "PY01-D08-1", type: "auth_matches", denial_code: "D08", text: "Authorization matches member, service and date", source: nwAuth }),
  rule({ id: "PY01-D02-1", type: "auth_units_remaining", denial_code: "D02", text: "Units within what is left on the authorization",
    source: doc(NW, "Northwind manual 4.5", "Claims that exceed the units remaining on the authorization will be denied.") }),
  rule({ id: "PY01-D03-1", type: "filing_limit", denial_code: "D03", text: "Received within 30 days",
    settings: { days: 30 }, effective_to: "2026-07-31",
    source: doc(NW, "Northwind manual 6.1", "Claims must be received within 30 calendar days of the date of service.") }),
  rule({ id: "PY01-D03-2", type: "filing_limit", denial_code: "D03", text: "Received within 45 days",
    settings: { days: 45 }, effective_from: "2026-08-01", proposed_by_ai: true,
    source: doc(NW_B, "Northwind bulletin 2026-07", "claims must be received within **45 calendar days** of the date of service") }),
  rule({ id: "PY01-D05-1", type: "no_duplicate", denial_code: "D05", text: "No duplicate claims",
    source: doc(NW, "Northwind manual 6.4", "Northwind denies any claim that duplicates one already received.") }),

  // PY02
  rule({ id: "PY02-D01-1", type: "verified_visit", denial_code: "D01", text: "Verified visit on the date of service",
    source: doc(HB, "Harbor guide, Visit verification", "Harbor pays only for care supported by a verified EVV visit on the date of service for the same member and service.") }),
  rule({ id: "PY02-D09-1", type: "units_within_verified_time", denial_code: "D09", text: "Units within verified time, whole units",
    settings: { rounding: "whole_units" },
    source: doc(HB, "Harbor guide, Visit verification", "Only complete 15-minute increments of verified time may be billed.") }),
  rule({ id: "PY02-D07-1", type: "auth_present", denial_code: "D07", text: "Authorization number on every claim", source: hbAuth }),
  rule({ id: "PY02-D08-1", type: "auth_matches", denial_code: "D08", text: "Authorization matches member, service and date", source: hbAuth }),
  rule({ id: "PY02-D02-1", type: "auth_units_remaining", denial_code: "D02", text: "Units within what is left on the authorization",
    source: doc(HB, "Harbor guide, Authorizations", "claims above the remaining balance are denied") }),
  rule({ id: "PY02-D04-1", type: "modifier_required", denial_code: "D04", text: "T1019 needs modifier U2",
    settings: { service: "T1019", modifier: "U2", when: "always" },
    source: doc(HB, "Harbor guide, Modifiers", "Personal care (T1019) must be billed with modifier **U2**.") }),
  rule({ id: "PY02-D06-1", type: "daily_max_units", denial_code: "D06", text: "At most 32 units a day, all services",
    settings: { max_units: 32 },
    source: doc(HB, "Harbor guide, Daily maximum", "A member may receive no more than **32 units per day** across all HCBS services combined.") }),
  rule({ id: "PY02-D05-1", type: "no_duplicate", denial_code: "D05", text: "No duplicate claims",
    source: doc(HB, "Harbor guide, Duplicates", "Harbor checks every claim against its claims history and denies duplicates.") }),

  // PY03
  rule({ id: "PY03-D01-1", type: "verified_visit", denial_code: "D01", text: "Verified visit on the date of service",
    source: doc(SM, "Summit handbook 9.1", "Summit requires a verified EVV record for each billed date of service, member and service.") }),
  rule({ id: "PY03-D09-1", type: "units_within_verified_time", denial_code: "D09", text: "Units within verified time, whole units",
    settings: { rounding: "whole_units" },
    source: doc(SM, "Summit handbook 9.1", "units above verified time will be denied") }),
  rule({ id: "PY03-D07-1", type: "auth_present", denial_code: "D07", text: "Authorization number on every claim",
    source: doc(SM, "Summit handbook 9.2", "A Summit authorization number is mandatory on every claim.") }),
  rule({ id: "PY03-D08-1", type: "auth_matches", denial_code: "D08", text: "Authorization matches member, service and date",
    source: doc(SM, "Summit handbook 9.2", "The authorization must be for the member and service billed and cover the date of service.") }),
  rule({ id: "PY03-D02-1", type: "auth_units_remaining", denial_code: "D02", text: "Units within what is left on the authorization",
    source: doc(SM, "Summit handbook 9.2", "claims exceeding the balance will be denied") }),
  rule({ id: "PY03-D03-1", type: "filing_limit", denial_code: "D03", text: "Received within 60 days",
    settings: { days: 60 },
    source: doc(SM, "Summit handbook 9.3", "Claims must be received within 60 calendar days of the date of service.") }),
  rule({ id: "PY03-D05-1", type: "no_duplicate", denial_code: "D05", text: "No duplicate claims",
    source: doc(SM, "Summit handbook 9.4", "Duplicate submissions are denied.") }),
  rule({ id: "PY03-D10-1", type: "units_multiple_of", denial_code: "D10", text: "Whole hours: units a multiple of 4",
    settings: { multiple: 4 }, effective_from: "2026-07-01",
    source: { kind: "history", label: "Learned from past denials", claim_count: 41,
      remark: "Contract amendment 3: services must be billed in whole hours" } }),
];

// What the AI read from the Harbor bulletin 2026-08 (pending at start).
export const harborBulletinAdds: Rule[] = [
  rule({ id: "PY02-D04-2", type: "modifier_required", denial_code: "D04", text: "Weekday T1019 needs modifier U2",
    settings: { service: "T1019", modifier: "U2", when: "weekday" }, effective_from: "2026-09-01", proposed_by_ai: true,
    source: doc(HB_B, "Harbor notice 2026-08", "Weekday T1019 continues to use U2.") }),
  rule({ id: "PY02-D04-3", type: "modifier_required", denial_code: "D04", text: "Weekend T1019 needs modifier U3",
    settings: { service: "T1019", modifier: "U3", when: "weekend" }, effective_from: "2026-09-01", proposed_by_ai: true,
    source: doc(HB_B, "Harbor notice 2026-08", "personal care (T1019) delivered on a **Saturday or Sunday** must be billed with modifier **U3** instead of U2") }),
];

export function ruleById(id: string): Rule {
  const found = rules.find((r) => r.id === id);
  if (!found) throw new Error(`Unknown sample rule ${id}`);
  return found;
}
