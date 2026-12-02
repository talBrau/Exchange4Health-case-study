import { ApiError, type Api } from "./client";

export async function call<T>(method: string, path: string, body?: unknown): Promise<T> {
  const res = await fetch(`/api${path}`, {
    method,
    headers: body === undefined ? undefined : { "Content-Type": "application/json" },
    body: body === undefined ? undefined : JSON.stringify(body),
  });
  if (!res.ok) {
    const payload = await res.json().catch(() => null);
    const err = payload?.error;
    throw new ApiError(res.status, err?.code ?? "http_error", err?.message ?? `Could not reach the server (${res.status})`);
  }
  if (res.status === 204) return undefined as T;
  return res.json() as Promise<T>;
}

const enc = encodeURIComponent;

export const httpApi: Api = {
  listClaims(f) {
    const params = new URLSearchParams();
    for (const [key, value] of Object.entries(f)) {
      if (value !== "") params.set(key, String(value));
    }
    return call("GET", `/claims?${params}`);
  },
  listAgencies: () => call("GET", "/agencies"),
  getClaim: (id) => call("GET", `/claims/${enc(id)}`),
  editClaim: (id, changes) => call("PATCH", `/claims/${enc(id)}`, changes),
  actOnSuggestion: (claimId, suggestionId, action) =>
    call("POST", `/claims/${enc(claimId)}/suggestions/${enc(suggestionId)}`, { action }),
  submitClaim: (id, confirm) => call("POST", `/claims/${enc(id)}/submit`, { confirm_with_findings: confirm }),

  listPayers: () => call("GET", "/payers"),
  getPayer: (id) => call("GET", `/payers/${enc(id)}`),
  getDocument: (id) => call("GET", `/documents/${enc(id)}`),

  addBulletin: (bulletin) => call("POST", "/bulletins", bulletin),
  listPendingProposals: () => call("GET", "/proposals?status=pending"),
  getProposal: (id) => call("GET", `/proposals/${enc(id)}`),
  decide: (id, decision) => call("POST", `/proposals/${enc(id)}/decision`, decision),

  resetDemo: () => call("POST", "/demo/reset"),
};
