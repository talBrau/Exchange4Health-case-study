import type { Api } from "./client";
import { httpApi } from "./http";
import { createSampleApi } from "./sample/sampleApi";

// VITE_API=sample uses the built-in sample data only. Anything else uses the backend at /api.
export const api: Api = import.meta.env.VITE_API === "sample" ? createSampleApi() : httpApi;
