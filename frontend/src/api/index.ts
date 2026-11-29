import type { Api } from "./client";
import { httpApi } from "./http";
import { createSampleApi } from "./sample/sampleApi";

// VITE_API=http uses the real backend at /api. Anything else uses the sample data.
export const api: Api = import.meta.env.VITE_API === "http" ? httpApi : createSampleApi();
