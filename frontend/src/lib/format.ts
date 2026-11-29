import type { SuggestionField } from "../api/types";

const MONTHS = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"];

// "2026-09-03" → "Sep 3, 2026". Parsed by hand to avoid time zone shifts.
export function fmtDate(iso: string | null): string {
  if (!iso) return "–";
  const [y, m, d] = iso.split("-").map(Number);
  return `${MONTHS[(m ?? 1) - 1]} ${d}, ${y}`;
}

// "2026-09-03T07:45" → "07:45"
export const fmtTime = (iso: string) => iso.slice(11, 16);

export const fmtMoney = (amount: string) => `$${amount}`;

export const minutesBetween = (start: string, end: string) => Math.round((Date.parse(end) - Date.parse(start)) / 60000);

export const SERVICES: Record<string, string> = {
  T1019: "Personal care",
  T1005: "Respite",
  S5125: "Attendant care",
};

export const FIELD_LABELS: Record<SuggestionField, string> = {
  units: "Units",
  modifier: "Modifier",
  auth_id: "Authorization",
};

export const DENIAL_CODES = ["D01", "D02", "D03", "D04", "D05", "D06", "D07", "D08", "D09", "D10", "D99"];

// api.md has no list of agencies. These are the 12 in the data pack.
export const AGENCIES = Array.from({ length: 12 }, (_, i) => `AG${String(i + 1).padStart(3, "0")}`);

export const plural = (n: number, word: string) => `${n} ${word}${n === 1 ? "" : "s"}`;
