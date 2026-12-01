import { ApiError, type Api } from "../client";
import type {
  AffectedClaim, ClaimDetail, ClaimEdit, ClaimRow, ClaimState, ClaimStatus, Edit, EditField, Proposal, ProposalChange, Rule,
} from "../types";
import { dayBefore } from "../../lib/format";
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

const MODIFIER_SCHEMA = {
  service: { type: "string", enum: ["T1019", "T1005", "S5125"], description: "The service code the modifier applies to." },
  modifier: { type: "string", description: "Two characters." },
  when: { type: "string", enum: ["always", "weekday", "weekend"], description: "Which dates of service." },
};

const HARBOR_BULLETIN = "PY02_harbor_bulletin_2026-08";

function harborProposal(): Proposal {
  const rule = baseRules.find((r) => r.id === "PY02-D04-1")!;
  return {
    id: "P1",
    payer: { id: "PY02", name: "Harbor Medicaid Plan" },
    status: "pending",
    document: { id: HARBOR_BULLETIN, title: "Provider Notice 2026-08", text: "" },
    result: "rule_change",
    summary: "Ends: T1019 needs modifier U2. Adds: U2 on weekdays; U3 on weekends.",
    message: null,
    unsupported_quotes: [],
    changes: [],
    effect: null,
    ends: [{
      id: rule.id, denial_code: rule.denial_code, text: rule.text, quote: quoteOf(harborBulletinAdds[1]!),
      effective_to: "2026-08-31", current_effective_to: null, edits: [],
    }],
    adds: harborBulletinAdds.map((r) => ({
      id: r.id, denial_code: r.denial_code, text: r.text, quote: quoteOf(r), type: r.type, settings: { ...r.settings },
      settings_schema: MODIFIER_SCHEMA, effective_from: r.effective_from, effective_to: null, edits: [],
    })),
    checks: [],
    affected: null,
    can_approve: false,
    revision: 0,
    decision: null,
  };
}

// Only for the sample's one proposal. The backend words any change.
function describeHarbor(p: Proposal): ProposalChange {
  const [weekday, weekend] = p.adds as [Proposal["adds"][0], Proposal["adds"][0]];
  const end = p.ends[0]!;
  const part = (r: typeof weekday, kind: "new" | "stays", text: string, label: string) =>
    ({ rule_id: r.id, kind, text, label, effective_from: r.effective_from, effective_to: r.effective_to });
  const one_date = [weekday, weekend].every((r) => r.effective_from && dayBefore(r.effective_from) === end.effective_to);
  const edits = p.adds.flatMap((r) => r.edits.map((e) => ({ label: e.field, original: e.original, current: e.current })));
  return {
    adds: p.adds.map((r) => r.id), ends: [end.id], one_date, effective_from: one_date ? weekday.effective_from : null,
    gaps: [], notes: [], edits, fields: ["modifier", "when"],
    parts: [
      part(weekend, "new", `T1019 on weekends needs ${weekend.settings.modifier}.`, "Weekends"),
      part(weekday, "stays", `${weekday.settings.modifier} stays on weekdays.`, "Weekdays"),
    ],
  };
}

const quoteOf = (r: Rule) => (r.source.kind === "document" ? r.source.quote : "");

// Open claims whose codes change if P1 is approved: before → after.
const harborAffected: AffectedClaim[] = [
  { claim_id: "C019445", before: ["D04"], after: [], fix_before: ["modifier U2"], fix_after: [] },
  { claim_id: "C019459", before: ["D04"], after: [], fix_before: ["modifier U2"], fix_after: [] },
  { claim_id: "C020934", before: ["D04"], after: [], fix_before: ["modifier U2"], fix_after: [] },
  { claim_id: "C021287", before: ["D02", "D04"], after: ["D02"], fix_before: ["modifier U2"], fix_after: [] },
  { claim_id: "C021224", before: ["D07", "D04"], after: ["D07"], fix_before: ["modifier U2"], fix_after: [] },
];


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

  // A small part of the checks the backend does.
  function recheck(p: Proposal) {
    p.document.text = documentOf(p.document.id).text;
    if (p.result !== "rule_change") return;
    const bad = p.adds.filter((r) => !/^[A-Z0-9]{2}$/.test(String(r.settings.modifier)));
    p.checks = [
      { name: "schema_valid", ok: !bad.length, message: bad.map((r) => `${r.id}: setting modifier`).join("; ") || null },
      { name: "quote_found", ok: p.adds.every((r) => p.document.text.includes(r.quote)), message: null },
    ];
    p.changes = [describeHarbor(p)];
    p.can_approve = p.status === "pending" && p.checks.every((c) => c.ok);
    p.affected = bad.length ? null : harborAffected.filter((a) => claimById(a.claim_id).state === "open");
    p.effect = p.affected && "5 open claims. 3 become ready, 2 have another problem.";
  }

  function linkOf(documentId: string) {
    const p = proposals.find((x) => x.document.id === documentId);
    return p ? { id: p.id, status: p.status, result: p.result } : null;
  }

  function proposalById(id: string) {
    const p = proposals.find((x) => x.id === id);
    if (!p) throw notFound(`Proposal ${id}`);
    return p;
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
        .map(({ id: docId, kind, title }) => ({ id: docId, kind, title, rule_count: rulesFromDoc(docId).length, proposal: linkOf(docId) })),
      history: [],
    })),

    getDocument: (id) => respond(() => {
      const doc = documentOf(id);
      return { ...doc, rules: rulesFromDoc(id), proposal: linkOf(id) };
    }),

    // No AI here: every bulletin has no rule change.
    addBulletin: (b) => respond(() => {
      const n = proposals.length + 1;
      const doc: SampleDocument = { id: `${b.payer_id}_new_${n}`, payer_id: b.payer_id, kind: "bulletin", title: b.title, text: b.text };
      docs.push(doc);
      proposals.push({
        ...harborProposal(), id: `P${n}`, payer: payerRef(b.payer_id), document: { id: doc.id, title: b.title, text: b.text },
        result: "no_change", summary: "No rule change", ends: [], adds: [],
      });
      return { proposal_id: `P${n}` };
    }, delay * 8),

    listPendingProposals: () => respond(() => proposals.filter((p) => p.status === "pending")
      .map(({ id, payer, document, summary, result, status }) => ({ id, payer, document_id: document.id, title: document.title, summary, result, status }))),

    getProposal: (id) => respond(() => {
      const p = proposalById(id);
      if (p.status === "pending") recheck(p);
      return p;
    }),

    editProposal: (id, { adds = [], ends = [] }) => respond(() => {
      const p = proposalById(id);
      for (const e of adds) {
        const rule = p.adds.find((r) => r.id === e.id);
        const original = harborBulletinAdds.find((r) => r.id === e.id);
        if (!rule || !original) throw notFound(`Rule ${e.id}`);
        Object.assign(rule, e);
        rule.edits = Object.keys(e.settings).filter((k) => e.settings[k] !== original.settings[k])
          .map((k) => ({ field: k, original: String(original.settings[k]), current: String(e.settings[k]) }));
      }
      for (const e of ends) Object.assign(p.ends.find((r) => r.id === e.id)!, e);
      p.revision += 1;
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
      rules.push(...structuredClone(harborBulletinAdds));
      ruleSetVersion[p.payer.id] = (ruleSetVersion[p.payer.id] ?? 1) + 1;
      // Fixed after-state: drop findings whose code is gone, and suggestions left with nothing to fix.
      // (Not modelled: a claim whose U3 → U2 fix was accepted before approval.)
      for (const a of p.affected ?? []) {
        const c = claimById(a.claim_id);
        const gone = c.findings.filter((f) => !a.after.includes(f.code)).map((f) => f.id);
        c.findings = c.findings.filter((f) => !gone.includes(f.id));
        c.suggestions = c.suggestions.filter((s) => !s.resolves.every((fid) => gone.includes(fid)));
      }
      p.status = "approved";
      p.can_approve = false;
      return { proposal: p, rule_set_version: ruleSetVersion[p.payer.id]!, changed_claims: (p.affected ?? []).map((a) => a.claim_id) };
    }),
  };
}
