import { useSyncExternalStore } from "react";

// Demo only: whether the biller has pressed Validate in this browser tab.
// Kept in sessionStorage so moving between pages or opening a claim link keeps it.
const KEY = "claims-check.validated";
const listeners = new Set<() => void>();

function read(): boolean {
  try {
    return sessionStorage.getItem(KEY) === "1";
  } catch {
    return memory;
  }
}

// Used when storage is blocked (private window, tests without it).
let memory = false;

export function setValidated(on: boolean) {
  memory = on;
  try {
    if (on) sessionStorage.setItem(KEY, "1");
    else sessionStorage.removeItem(KEY);
  } catch {
    // memory above is enough for this tab
  }
  listeners.forEach((l) => l());
}

export function useValidated(): boolean {
  return useSyncExternalStore(
    (l) => {
      listeners.add(l);
      return () => listeners.delete(l);
    },
    read,
  );
}

export const reducedMotion = () => window.matchMedia?.("(prefers-reduced-motion: reduce)").matches ?? false;
