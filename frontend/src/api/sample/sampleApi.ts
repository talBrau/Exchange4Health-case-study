import { ApiError, type Api } from "../client";
import type {
  AffectedClaim, Check, ClaimDetail, ClaimEdit, ClaimRow, ClaimState, ClaimStatus, Edit, EditField, Proposal, ProposalResult, Rule,
} from "../types";
import { alsoChanges, authorizations, loadClaims, type SampleClaim } from "./claims";
import { documents as baseDocuments, type SampleDocument } from "./documents";
import { harborBulletinAdds, rules as baseRules } from "./rules";

// An in-memory stand-in for the backend. It does not check claims: every change it makes
// comes from fixed before/after data in claims.ts and the proposals below.

const payers = [
  { id: "PY01", name: "Northwind Health Plan" },
  { id: "PY02", name: "Harbor Medicaid Plan" },
  { id: "PY03", name: "Summit Care Partners" },
];

const HARBOR_BULLETIN = "PY02_harbor_bulletin_2026-08";

function harborProposal(): Proposal {
  return {
    id: "P1",
    payer: { id: "PY02", name: "Harbor Medicaid Plan" },
    status: "pending",
    document: { id: HARBOR_BULLETIN, title: "Provider Notice 2026-08", text: "" },
    result: "rule_change",
    summary: "Weekend T1019 needs U3",
    message: null,
    ends: [{ ...baseRules.find((r) => r.id === "PY02-D04-1")!, effective_to: "2026-08-31" }],
    adds: structuredClone(harborBulletinAdds),
    yaml_diff: "",
    checks: [],
    affected: [],
    can_approve: false,
  };
}

// Open claims whose codes change if P1 is approved: before → after.
const harborAffected: AffectedClaim[] = [
  { claim_id: "C019445", before: ["D04"], after: [] },
  { claim_id: "C019459", before: ["D04"], after: [] },
  { claim_id: "C020934", before: ["D04"], after: [] },
  { claim_id: "C021287", before: ["D02", "D04"], after: ["D02"] },
  { claim_id: "C021224", before: ["D07", "D04"], after: ["D07"] },
];

const SETTING_VALUES: Record<string, string[]> = {
  service: ["T1019", "T1005", "S5125"],
  modifier: ["U1", "U2", "U3"],
  when: ["always", "weekday", "weekend"],
};

const wait = (ms: number) => new Promise((resolve) => setTimeout(resolve, ms));
const notFound = (what: string) => new ApiError(404, "not_found", `${what} not found`);

export function createSampleApi({ delay = 200 }: { delay?: number } = {}): Api {
  const claims = loadClaims();
  const rules: Rule[] = structuredClone(baseRules);
  const docs: SampleDocument[] = [...baseDocuments];
  const proposals: Proposal[] = [harborProposal()];
  const ruleSetVersion: Record<string, number> = { PY01: 1, PY02: 1, PY03: 1 };
  const originalAuth = new Map<string, SampleClaim["authorization"]>();
  const originals = new Map(claims.map((c) => [c.id, { ...c }]));
  recheck(proposals[0]!);

  // --- helpers ---------------------------------------------------------------

  const respond = async <T>(make: () => T, ms = delay): Promise<T> => {
    await wait(ms);
    return structuredClone(make());
  };

  function claimById(id: string) {
    const claim = claims.find((c) => c.id === id);
    if (!claim) throw notFound(`Claim ${id}`);
    return claim;
  }

  function payerRef(id: string) {
    const payer = payers.find((p) => p.id === id);
    if (!payer) throw notFound(`Payer ${id}`);
    return payer;
  }

  function statusOf(c: SampleClaim): ClaimStatus | null {
    if (c.state !== "open" && c.state !== "submitted") return null;
    const open = c.findings.filter((f) => !f.resolved).map((f) => f.id);
    if (c.suggestions.some((s) => s.state === "pending" && s.resolves.some((id) => open.includes(id)))) return "suggested_fix";
    return open.length ? "needs_review" : "ready";
  }

  function toRow(c: SampleClaim): ClaimRow {
    const open = c.findings.filter((f) => !f.resolved).map((f) => f.code);
    const codes = c.state === "paid" ? [] : c.state === "denied" ? [c.outcome?.code ?? "D99"] : open;
    return {
      id: c.id, agency_id: c.agency_id, payer: payerRef(c.payer_id), patient_id: c.patient_id,
      service: c.service, service_date: c.service_date, submitted_date: c.submitted_date,
      units: c.units, amount: c.amount, state: c.state, status: statusOf(c), codes,
      predicted_code: c.state === "open" || c.state === "submitted" ? (codes[0] ?? null) : null,
    };
  }

  // Every field that differs from what was imported.
  function editsOf(c: SampleClaim): Edit[] {
    const text = (claim: SampleClaim, field: EditField) => (claim[field] === null ? null : String(claim[field]));
    const fields: EditField[] = ["units", "modifier", "auth_id", "frequency_code", "original_claim_id"];
    return fields
      .map((field) => ({ field, original: text(originals.get(c.id)!, field), current: text(c, field) }))
      .filter((e) => e.original !== e.current);
  }

  function toDetail(c: SampleClaim): ClaimDetail {
    const { auth_id, modifier, frequency_code, original_claim_id, findings, suggestions, visits, authorization, outcome } = c;
    return { ...toRow(c), auth_id, modifier, frequency_code, original_claim_id, edits: editsOf(c), findings, suggestions, visits, authorization, outcome };
  }

  function setField(c: SampleClaim, field: string, value: string | null) {
    if (field === "units") {
      const rate = Number(c.amount) / c.units;
      c.units = Number(value);
      c.amount = (rate * c.units).toFixed(2);
    } else if (field === "modifier") {
      c.modifier = value;
    } else if (field === "auth_id") {
      if (!originalAuth.has(c.id)) originalAuth.set(c.id, c.authorization);
      c.auth_id = value;
      c.authorization = value ? (authorizations[value] ?? null) : (originalAuth.get(c.id) ?? null);
    }
  }

  function documentOf(id: string) {
    const doc = docs.find((d) => d.id === id);
    if (!doc) throw notFound(`Document ${id}`);
    return doc;
  }

  const rulesFromDoc = (docId: string) =>
    rules.filter((r) => r.source.kind === "document" && r.source.document_id === docId);

  // Validation the backend would do: settings schema and the exact quote.
  function recheck(p: Proposal) {
    const doc = documentOf(p.document.id);
    p.document.text = doc.text;
    if (p.result !== "rule_change") {
      p.checks = [];
      p.can_approve = false;
      return;
    }
    const bad = p.adds.flatMap((r) => Object.entries(r.settings)
      .filter(([k, v]) => SETTING_VALUES[k] && !SETTING_VALUES[k].includes(String(v)))
      .map(([k, v]) => `${k} "${v}" is not one of ${SETTING_VALUES[k]!.join(", ")}`));
    const badDate = p.adds.some((r) => r.effective_from !== null && !/^\d{4}-\d{2}-\d{2}$/.test(r.effective_from));
    if (badDate) bad.push("effective_from must be YYYY-MM-DD");
    const missingQuote = p.adds.some((r) => r.source.kind === "document" && !doc.text.includes(r.source.quote));
    p.checks = [
      { name: "schema_valid", ok: bad.length === 0, message: bad.join("; ") || null },
      { name: "quote_found", ok: !missingQuote, message: missingQuote ? "The quote is not in the document." : null },
    ];
    // Only Harbor's bulletin has fixed affected claims; a later start date drops earlier services.
    const from = p.adds[0]?.effective_from ?? "";
    p.affected = p.id === "P1"
      ? harborAffected.filter((a) => claimById(a.claim_id).service_date >= from && claimById(a.claim_id).state === "open")
      : [];
    p.yaml_diff = p.adds.map((r) => `+ ${r.id}: ${JSON.stringify(r.settings)} from ${r.effective_from}`).join("\n");
    p.can_approve = p.status === "pending" && p.checks.every((c: Check) => c.ok);
  }

  function proposalById(id: string) {
    const p = proposals.find((x) => x.id === id);
    if (!p) throw notFound(`Proposal ${id}`);
    return p;
  }

  // Sample stand-in for the AI reader. Picks a result from a few words in the text.
  function readBulletin(text: string): { result: ProposalResult; summary: string; message: string | null } {
    if (/no change|unchanged/i.test(text)) return { result: "no_change", summary: "No rule change found", message: null };
    if (/per week|weekly/i.test(text)) {
      return { result: "new_type_needed", summary: "Weekly unit limit", message: "No rule type counts units per week." };
    }
    return { result: "rule_change", summary: "Filing limit changes", message: null };
  }

  // --- the API ---------------------------------------------------------------

  return {
    listClaims: (f) => respond(() => {
      const matches = claims.filter((c) =>
        (!f.payer || c.payer_id === f.payer) &&
        (!f.agency || c.agency_id === f.agency) &&
        (!f.q || c.id.toLowerCase().includes(f.q.trim().toLowerCase())) &&
        (!f.code || toRow(c).codes.includes(f.code)));
      const counts: Record<ClaimState, number> = { open: 0, submitted: 0, paid: 0, denied: 0 };
      for (const c of matches) counts[c.state] += 1;
      const items = matches
        .filter((c) => c.state === f.state && (!f.status || statusOf(c) === f.status))
        .sort((a, b) => a.submitted_date.localeCompare(b.submitted_date) || a.id.localeCompare(b.id));
      const start = (f.page - 1) * f.page_size;
      return { items: items.slice(start, start + f.page_size).map(toRow), total: items.length, page: f.page, page_size: f.page_size, counts };
    }),

    getClaim: (id) => respond(() => toDetail(claimById(id))),

    listAgencies: () => respond(() => [...new Set(claims.map((c) => c.agency_id))].sort()),

    // Keeps the values, but checks nothing: sample findings are fixed.
    editClaim: (id, changes: ClaimEdit) => respond(() => {
      const c = claimById(id);
      if (c.state !== "open") throw new ApiError(409, "not_open", "This claim is no longer open.");
      for (const [field, value] of Object.entries(changes)) {
        if (field === "frequency_code") c.frequency_code = Number(value);
        else if (field === "original_claim_id") c.original_claim_id = value as string | null;
        else setField(c, field, value === null ? null : String(value));
      }
      return { claim: toDetail(c), also_changed: [] };
    }),

    actOnSuggestion: (claimId, suggestionId, action) => respond(() => {
      const c = claimById(claimId);
      if (c.state !== "open") throw new ApiError(409, "not_open", "This claim is no longer open.");
      const s = c.suggestions.find((x) => x.id === suggestionId);
      if (!s) throw notFound(`Suggestion ${suggestionId}`);
      const resolve = (value: boolean) => c.findings.forEach((f) => { if (s.resolves.includes(f.id)) f.resolved = value; });
      const effects = alsoChanges[s.id] ?? [];

      if (action === "dismiss") {
        s.state = "dismissed";
      } else if (action === "accept") {
        s.state = "accepted";
        setField(c, s.field, s.proposed);
        resolve(true);
        for (const e of effects) {
          const other = claimById(e.claimId);
          other.findings.push(structuredClone(e.add));
          if (other.authorization) other.authorization.units_left = e.unitsLeft[1];
        }
      } else if (s.state === "accepted") {
        s.state = "pending";
        setField(c, s.field, s.current);
        resolve(false);
        for (const e of effects) {
          const other = claimById(e.claimId);
          other.findings = other.findings.filter((f) => f.id !== e.add.id);
          if (other.authorization) other.authorization.units_left = e.unitsLeft[0];
        }
      } else {
        s.state = "pending";
      }
      const changed = action === "dismiss" ? [] : effects.map((e) => e.claimId);
      return { claim: toDetail(c), also_changed: changed };
    }),

    submitClaim: (id, confirm) => respond(() => {
      const c = claimById(id);
      if (c.state !== "open") throw new ApiError(409, "not_open", "This claim is no longer open.");
      const open = c.findings.filter((f) => !f.resolved);
      if (open.length && !confirm) {
        throw new ApiError(409, "has_findings", `${open.length} finding(s) not resolved: ${open.map((f) => f.code).join(", ")}`);
      }
      c.state = "submitted";
      return toDetail(c);
    }),

    listPayers: () => respond(() => payers.map((p) => ({
      ...p,
      rule_count: rules.filter((r) => r.id.startsWith(p.id)).length,
      pending_count: proposals.filter((x) => x.payer.id === p.id && x.status === "pending").length,
    }))),

    getPayer: (id) => respond(() => ({
      ...payerRef(id),
      rule_set_version: ruleSetVersion[id] ?? 1,
      rules: rules.filter((r) => r.id.startsWith(id)),
      documents: docs.filter((d) => d.payer_id === id)
        .map(({ id: docId, kind, title }) => ({ id: docId, kind, title, rule_count: rulesFromDoc(docId).length })),
    })),

    getDocument: (id) => respond(() => {
      const doc = documentOf(id);
      const pending = proposals.find((p) => p.document.id === id && p.status === "pending");
      return { ...doc, rules: rulesFromDoc(id), proposal_id: pending?.id ?? null };
    }),

    addBulletin: (b) => respond(() => {
      payerRef(b.payer_id);
      if (!b.text.trim()) throw new ApiError(400, "empty_text", "Paste the bulletin text.");
      const n = proposals.length + 1;
      const doc: SampleDocument = { id: `${b.payer_id}_bulletin_new_${n}`, payer_id: b.payer_id, kind: "bulletin", title: b.title || `Bulletin ${n}`, text: b.text };
      docs.push(doc);
      const read = readBulletin(b.text);
      const p: Proposal = {
        id: `P${n}`, payer: payerRef(b.payer_id), status: "pending",
        document: { id: doc.id, title: doc.title, text: doc.text }, ...read,
        ends: [], yaml_diff: "", checks: [], affected: [], can_approve: false,
        // The stand-in "quotes" a sentence that is not in the text, so the quote check fails.
        adds: read.result !== "rule_change" ? [] : [{
          id: `${b.payer_id}-D03-${n}`, type: "filing_limit", text: "Received within 90 days", denial_code: "D03",
          settings: { days: 90 }, effective_from: "2027-01-01", effective_to: null, proposed_by_ai: true,
          source: { kind: "document", document_id: doc.id, label: doc.title, quote: "claims must be received within 90 days" },
        }],
      };
      recheck(p);
      proposals.push(p);
      return { proposal_id: p.id };
    }, delay * 8),

    listPendingProposals: () => respond(() => proposals.filter((p) => p.status === "pending")
      .map(({ id, payer, document, summary, result }) => ({ id, payer, document_id: document.id, summary, result }))),

    getProposal: (id) => respond(() => {
      const p = proposalById(id);
      if (p.status === "pending") recheck(p);
      return p;
    }),

    editProposal: (id, edits) => respond(() => {
      const p = proposalById(id);
      if (p.status !== "pending") throw new ApiError(409, "not_pending", "This proposal is already decided.");
      for (const e of edits) {
        const rule = p.adds.find((r) => r.id === e.id);
        if (!rule) throw notFound(`Rule ${e.id}`);
        rule.settings = e.settings;
        rule.effective_from = e.effective_from;
      }
      recheck(p);
      return p;
    }),

    decide: (id, decision) => respond(() => {
      const p = proposalById(id);
      if (decision.action === "reject") {
        if (p.status !== "pending") throw new ApiError(409, "not_pending", "This proposal is already decided.");
        p.status = "rejected";
        p.can_approve = false;
        return { proposal: p, rule_set_version: ruleSetVersion[p.payer.id] ?? 1, changed_claims: [] };
      }
      if (!p.can_approve) throw new ApiError(409, "cannot_approve", "This proposal cannot be approved.");
      for (const ended of p.ends) {
        const rule = rules.find((r) => r.id === ended.id);
        if (rule) rule.effective_to = ended.effective_to;
      }
      rules.push(...structuredClone(p.adds));
      ruleSetVersion[p.payer.id] = (ruleSetVersion[p.payer.id] ?? 1) + 1;
      // Fixed after-state: drop findings whose code is gone, and suggestions left with nothing to fix.
      // (Not modelled: a claim whose U3 → U2 fix was accepted before approval.)
      for (const a of p.affected) {
        const c = claimById(a.claim_id);
        const gone = c.findings.filter((f) => !a.after.includes(f.code)).map((f) => f.id);
        c.findings = c.findings.filter((f) => !gone.includes(f.id));
        c.suggestions = c.suggestions.filter((s) => !s.resolves.every((fid) => gone.includes(fid)));
      }
      p.status = "approved";
      p.can_approve = false;
      return { proposal: p, rule_set_version: ruleSetVersion[p.payer.id]!, changed_claims: p.affected.map((a) => a.claim_id) };
    }),
  };
}
