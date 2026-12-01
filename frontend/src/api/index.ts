import type { Api } from "./client";
import { httpApi } from "./http";
import { createSampleApi } from "./sample/sampleApi";

// Bulletins and proposals have no backend yet (part 2): these screens use sample data, and say so.
function withSampleProposals(real: Api): Api {
  const { addBulletin, listPendingProposals, getProposal, editProposal, decide } = createSampleApi();
  return {
    ...real,
    addBulletin,
    editProposal,
    decide,
    listPendingProposals: async () => (await listPendingProposals()).map((p) => ({ ...p, summary: `${p.summary} (sample)` })),
    getProposal: async (id) => {
      const p = await getProposal(id);
      return { ...p, summary: `${p.summary} (sample)` };
    },
  };
}

// VITE_API=sample uses the built-in sample data only. Anything else uses the backend at /api.
export const api: Api = import.meta.env.VITE_API === "sample" ? createSampleApi() : withSampleProposals(httpApi);
