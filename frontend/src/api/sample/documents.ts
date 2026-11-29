// The payer documents, read straight from the original data pack.
import northwindManual from "../../../../data/payers/PY01_northwind_provider_manual.md?raw";
import northwindBulletin from "../../../../data/payers/PY01_northwind_bulletin_2026-07.md?raw";
import harborManual from "../../../../data/payers/PY02_harbor_provider_manual.md?raw";
import harborBulletin from "../../../../data/payers/PY02_harbor_bulletin_2026-08.md?raw";
import summitManual from "../../../../data/payers/PY03_summit_provider_manual.md?raw";

export interface SampleDocument {
  id: string;
  payer_id: string;
  kind: "manual" | "bulletin";
  title: string;
  text: string;
}

export const documents: SampleDocument[] = [
  { id: "PY01_northwind_provider_manual", payer_id: "PY01", kind: "manual", title: "HCBS Provider Manual (extract)", text: northwindManual },
  { id: "PY01_northwind_bulletin_2026-07", payer_id: "PY01", kind: "bulletin", title: "Provider Bulletin 2026-07", text: northwindBulletin },
  { id: "PY02_harbor_provider_manual", payer_id: "PY02", kind: "manual", title: "Provider Billing Guide, HCBS chapter (extract)", text: harborManual },
  { id: "PY02_harbor_bulletin_2026-08", payer_id: "PY02", kind: "bulletin", title: "Provider Notice 2026-08", text: harborBulletin },
  { id: "PY03_summit_provider_manual", payer_id: "PY03", kind: "manual", title: "Network Provider Handbook (extract)", text: summitManual },
];
