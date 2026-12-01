import { call } from "../api/http";

// `POST /assistant` in context/api.md.
export interface Ref {
  kind: "claim" | "rule" | "document" | "proposal" | "authorization" | "search";
  id: string;
  label: string;
  payer_id: string | null;
  document_id: string | null;
}

export interface Answer {
  text: string;
  sources: Ref[];
  links: Ref[];
}

export interface Message {
  role: "user" | "assistant";
  text: string;
  answer?: Answer;
}

export const MAX_MESSAGES = 19;

export function ask(messages: Message[], claimId: string | null): Promise<Answer> {
  // The newest ones, from a question to a question.
  const sent = messages.slice(-MAX_MESSAGES).map(({ role, text }) => ({ role, text: text.slice(0, 8000) }));
  return call("POST", "/assistant", { messages: sent, claim_id: claimId });
}

const OPEN = "open-assistant";
export const openAssistant = () => window.dispatchEvent(new Event(OPEN));
export function onOpenAssistant(listener: () => void) {
  window.addEventListener(OPEN, listener);
  return () => window.removeEventListener(OPEN, listener);
}
