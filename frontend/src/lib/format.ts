import type { EditField } from "../api/types";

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

export const FIELD_LABELS: Record<EditField, string> = {
  units: "Units",
  modifier: "Modifier",
  auth_id: "Authorization",
  frequency_code: "Type",
  original_claim_id: "Corrects",
};

export const DENIAL_CODES = ["D01", "D02", "D03", "D04", "D05", "D06", "D07", "D08", "D09", "D10", "D99"];

export const plural = (n: number, word: string) => `${n} ${word}${n === 1 ? "" : "s"}`;

// "2026-09-01" → "2026-08-31"
export function dayBefore(iso: string): string {
  const d = new Date(`${iso}T00:00:00Z`);
  d.setUTCDate(d.getUTCDate() - 1);
  return d.toISOString().slice(0, 10);
}

// Names of a rule's settings and their fixed values.
const WORDS: Record<string, string> = {
  when: "Days", always: "Every day", weekday: "Weekdays", weekend: "Weekends",
  "8_minute": "8-minute rule", whole_units: "Whole units",
};

export const settingLabel = (name: string) => WORDS[name] ?? (name.charAt(0).toUpperCase() + name.slice(1)).replaceAll("_", " ");
export const settingValue = (value: string) => WORDS[value] ?? value;
