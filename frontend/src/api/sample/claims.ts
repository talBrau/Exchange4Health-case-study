import type { Authorization, ClaimState, Finding, Outcome, Suggestion, SuggestionField, Visit } from "../types";
import rows from "./claims.json";
import { ruleById } from "./rules";

// claims.json: 34 claims copied from data/ (claim, its EVV visits, its authorization).
// Past claims all have submitted dates before 2026-10-13.
// Findings, suggestions and "also changed" below are ILLUSTRATIVE: hand-written to show
// every state on screen. The real checker in backend/ decides them; this file does not.

export interface SampleClaim {
  id: string;
  agency_id: string;
  payer_id: string;
  patient_id: string;
  service: string;
  service_date: string;
  submitted_date: string;
  units: number;
  amount: string;
  state: ClaimState;
  auth_id: string | null;
  modifier: string | null;
  frequency_code: number;
  original_claim_id: string | null;
  visits: Visit[];
  authorization: Authorization | null;
  outcome: Outcome | null;
  findings: Finding[];
  suggestions: Suggestion[];
}

// Like the engine's: one fixed text per rule type.
const NEXT_STEPS: Record<string, string> = {
  D01: "Get the visit verified before submitting. A pending or rejected visit does not count.",
  D02: "Request a new authorization from the payer.",
  D03: "The deadline has passed. Nothing on the claim can fix this.",
  D04: "Use the modifier the payer requires.",
  D05: "If this corrects the earlier claim, submit it as a correction. Otherwise do not submit it.",
  D06: "Check this claim and the patient's other claims that day against the visits.",
  D07: "Add the authorization number that covers this patient, service and date.",
  D08: "Quote the authorization that covers this patient, service and date. If there is none, request one.",
  D09: "Check the visit record and how its minutes were rounded to units.",
  D10: "The payer pays in fixed increments. Check the visit record and the contract.",
};

const REASONS: Record<SuggestionField, string> = {
  units: "The payer does not count the minutes left over. If the visit time is wrong, correct the visit instead.",
  modifier: "The modifier the rule requires.",
  auth_id: "The only authorization for this payer, patient, service and date.",
};

function finding(claimId: string, ruleId: string, title: string, message: string,
  claim: string, record_label: string, record: string): Finding {
  const rule = ruleById(ruleId);
  return {
    id: `${claimId}-${rule.id}`, code: rule.denial_code, title, message, next_step: NEXT_STEPS[rule.denial_code]!, resolved: false,
    evidence: { claim, record_label, record }, rule_id: rule.id, source: rule.source,
  };
}

function suggestion(claimId: string, field: SuggestionField, current: string | null, proposed: string, rules: string[]): Suggestion {
  return { id: `${claimId}-${field}`, field, current, proposed, reason: REASONS[field], resolves: rules.map((r) => `${claimId}-${r}`), state: "pending" };
}

// Harbor weekend T1019 claims billed U3, flagged while the current rule says U2 always.
const weekendU2 = (id: string) =>
  finding(id, "PY02-D04-1", "Modifier U2 required", "T1019 is billed with U3. The rule asks for U2.", "U3", "Rule", "U2");

const seeds: Record<string, Pick<SampleClaim, "findings" | "suggestions">> = {
  C019757: {
    findings: [
      finding("C019757", "PY03-D09-1", "Units above verified time", "Claim has 34 units. Verified visits support 32.", "34 units", "Visit", "32 units (483 min)"),
      finding("C019757", "PY03-D10-1", "Not whole hours", "34 units is not a multiple of 4.", "34 units", "Rule", "Multiple of 4"),
    ],
    suggestions: [],
  },
  C020537: {
    findings: [
      finding("C020537", "PY03-D09-1", "Units above verified time", "Claim has 9 units. Verified visits support 8.", "9 units", "Visit", "8 units (122 min)"),
      finding("C020537", "PY03-D07-1", "Authorization missing", "Authorization number is missing.", "empty", "Matching authorization", "AUTH12126"),
      finding("C020537", "PY03-D10-1", "Not a multiple of the billing increment", "Units must be a multiple of 4.", "9 units", "Billing increment", "4 units"),
    ],
    suggestions: [
      suggestion("C020537", "units", "9", "8", ["PY03-D09-1", "PY03-D10-1"]),
      suggestion("C020537", "auth_id", null, "AUTH12126", ["PY03-D07-1"]),
    ],
  },
  C019933: {
    findings: [finding("C019933", "PY03-D07-1", "Authorization missing", "No authorization number on the claim.", "None", "Authorization", "AUTH11348 covers S5125, Sep 1 – Nov 30")],
    suggestions: [suggestion("C019933", "auth_id", null, "AUTH11348", ["PY03-D07-1"])],
  },
  C019878: {
    findings: [finding("C019878", "PY03-D07-1", "Authorization missing", "No authorization number on the claim.", "None", "Authorization", "AUTH13133 covers T1019, Sep 1 – Nov 30")],
    suggestions: [suggestion("C019878", "auth_id", null, "AUTH13133", ["PY03-D07-1"])],
  },
  C019627: {
    findings: [finding("C019627", "PY02-D08-1", "Authorization expired", "AUTH13917 ended Aug 31. Service date is Sep 30.", "AUTH13917", "Authorization", "AUTH13920 covers S5125, Sep 1 – Nov 30")],
    suggestions: [suggestion("C019627", "auth_id", "AUTH13917", "AUTH13920", ["PY02-D08-1"])],
  },
  C019937: {
    findings: [finding("C019937", "PY01-D02-1", "Above authorized units", "Claim has 9 units. 5 are left.", "9 units", "Authorization", "5 units left")],
    suggestions: [],
  },
  C020441: {
    findings: [finding("C020441", "PY01-D09-1", "Units above verified time", "Claim has 8 units. Verified visits support 7.", "8 units", "Visit", "7 units (112 min)")],
    suggestions: [suggestion("C020441", "units", "8", "7", ["PY01-D09-1"])],
  },
  C019250: {
    findings: [finding("C019250", "PY01-D09-1", "Units above verified time", "Claim has 29 units. Verified visits support 28.", "29 units", "Visit", "28 units (414 min)")],
    suggestions: [],
  },
  C018952: {
    findings: [finding("C018952", "PY01-D03-2", "Filed too late", "Submitted 68 days after service. Limit is 45.", "Submitted Dec 29", "Limit", "Dec 6")],
    suggestions: [],
  },
  C019112: {
    findings: [finding("C019112", "PY02-D01-1", "No verified visit", "The only visit that day was rejected.", "Sep 12", "Visit", "Rejected")],
    suggestions: [],
  },
  C021582: {
    findings: [finding("C021582", "PY01-D05-1", "Duplicate claim", "Same patient, service and date as C013767.", "New claim", "Earlier claim", "C013767")],
    suggestions: [],
  },
  C019233: {
    findings: [finding("C019233", "PY03-D10-1", "Not whole hours", "7 units is not a multiple of 4.", "7 units", "Rule", "Multiple of 4")],
    suggestions: [],
  },
  C019445: { findings: [weekendU2("C019445")], suggestions: [suggestion("C019445", "modifier", "U3", "U2", ["PY02-D04-1"])] },
  C019459: { findings: [weekendU2("C019459")], suggestions: [suggestion("C019459", "modifier", "U3", "U2", ["PY02-D04-1"])] },
  C020934: { findings: [weekendU2("C020934")], suggestions: [suggestion("C020934", "modifier", "U3", "U2", ["PY02-D04-1"])] },
  C021287: {
    findings: [
      finding("C021287", "PY02-D02-1", "Above authorized units", "Claim has 24 units. 20 are left.", "24 units", "Authorization", "20 units left"),
      weekendU2("C021287"),
    ],
    suggestions: [suggestion("C021287", "modifier", "U3", "U2", ["PY02-D04-1"])],
  },
  C021224: {
    findings: [
      finding("C021224", "PY02-D07-1", "Authorization missing", "No authorization number on the claim.", "None", "Authorization", "AUTH13714 covers T1019, Sep 1 – Nov 30"),
      weekendU2("C021224"),
    ],
    suggestions: [
      suggestion("C021224", "auth_id", null, "AUTH13714", ["PY02-D07-1"]),
      suggestion("C021224", "modifier", "U3", "U2", ["PY02-D04-1"]),
    ],
  },
  // Submitted anyway, with its finding still open.
  C019699: { findings: [weekendU2("C019699")], suggestions: [] },
};

// Authorizations a suggested auth_id would attach (from data/authorizations.csv).
export const authorizations: Record<string, Authorization> = {
  AUTH11348: { id: "AUTH11348", start: "2026-09-01", end: "2026-11-30", units: 96, units_left: 96 },
  AUTH13133: { id: "AUTH13133", start: "2026-09-01", end: "2026-11-30", units: 136, units_left: 136 },
  AUTH12126: { id: "AUTH12126", start: "2026-09-01", end: "2026-11-30", units: 80, units_left: 80 },
  AUTH13920: { id: "AUTH13920", start: "2026-09-01", end: "2026-11-30", units: 48, units_left: 48 },
  AUTH13714: { id: "AUTH13714", start: "2026-09-01", end: "2026-11-30", units: 92, units_left: 20 },
};

// Units left as the illustrative findings say (the copied ledger is partial).
const unitsLeft: Record<string, number> = { C019937: 5, C021287: 20, C020975: 30 };

// Fixed "re-check" results: accepting this suggestion changes these other claims.
// C020441 then gets paid and uses 7 units of AUTH10854, so C020975 no longer fits.
export const alsoChanges: Record<string, { claimId: string; add: Finding; unitsLeft: [before: number, after: number] }[]> = {
  "C020441-units": [{
    claimId: "C020975",
    add: finding("C020975", "PY01-D02-1", "Above authorized units", "Claim has 30 units. 23 are left.", "30 units", "Authorization", "23 units left"),
    unitsLeft: [30, 23],
  }],
};

export function loadClaims(): SampleClaim[] {
  return (rows as Omit<SampleClaim, "findings" | "suggestions">[]).map((row) => {
    const seed = seeds[row.id] ?? { findings: [], suggestions: [] };
    const left = unitsLeft[row.id];
    const authorization = row.authorization && left !== undefined ? { ...row.authorization, units_left: left } : row.authorization;
    return structuredClone({ ...row, authorization, ...seed });
  });
}
