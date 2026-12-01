import { useEffect, useRef, useState } from "react";
import { createPortal } from "react-dom";
import { useLocation } from "react-router-dom";
import { Icon } from "../components/Icon";
import { AnswerText, RefLink } from "./AnswerText";
import { ask, onOpenAssistant, openAssistant, type Message } from "./ask";
import "./assistant.css";

const EXAMPLES = ["Which claims will likely be denied?", "Why would C020691 be denied?", "Which claims have a suggested fix?"];
const EXAMPLES_FOR_CLAIM = ["Why would this claim be denied?", "How do I fix it?", "Write a message to the coordinator"];

// Own shapes, as the shared icons have none of these.
const PATHS = {
  newChat: "M12 4H6a2 2 0 0 0-2 2v12a2 2 0 0 0 2 2h12a2 2 0 0 0 2-2v-6M18.4 3.6a1.8 1.8 0 0 1 2.5 2.5L12 15l-3.5 1 1-3.5z",
  collapse: "M6 6l6 6-6 6M13 6l6 6-6 6",
  up: "M12 19V5M6 11l6-6 6 6",
};
const Shape = ({ name }: { name: keyof typeof PATHS }) => (
  <svg className="ico" viewBox="0 0 24 24" aria-hidden="true"><path d={PATHS[name]} /></svg>
);
const Avatar = () => <span className="assistant-avatar" aria-hidden="true"><Icon name="spark" /></span>;

// For inside an open claim, which covers the floating button.
export const AssistantButton = () => (
  <button className="icon-btn" aria-label="Ask about this claim" onClick={openAssistant}><Icon name="spark" /></button>
);

// Stays mounted, so closing the panel keeps the conversation. It is only in the browser's memory.
export function Assistant() {
  const { pathname, search } = useLocation();
  const claimId = pathname === "/claims" ? new URLSearchParams(search).get("claim") : null;
  const [open, setOpen] = useState(false);
  const [messages, setMessages] = useState<Message[]>([]);
  const [draft, setDraft] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const input = useRef<HTMLTextAreaElement>(null);
  const log = useRef<HTMLDivElement>(null);
  const cameFrom = useRef<HTMLElement | null>(null);
  const round = useRef<HTMLButtonElement>(null);
  const wasOpen = useRef(false);
  // Goes up on clear, so an answer to a cleared question is dropped.
  const conversation = useRef(0);

  useEffect(() => onOpenAssistant(() => {
    // Not every browser focuses a button that is clicked.
    const active = document.activeElement;
    cameFrom.current = active instanceof HTMLElement && active !== document.body ? active : round.current;
    setOpen(true);
    input.current?.focus();
  }), []);
  useEffect(() => {
    if (open) input.current?.focus();
    else if (wasOpen.current) cameFrom.current?.focus();
    wasOpen.current = open;
  }, [open]);
  useEffect(() => {
    log.current?.lastElementChild?.scrollIntoView?.({ block: "nearest" });
  }, [messages, busy, error, open]);

  const close = () => setOpen(false);

  async function send(question: string) {
    const text = question.trim();
    if (!text || busy) return;
    const asked: Message[] = [...messages, { role: "user", text }];
    const mine = conversation.current;
    setMessages(asked);
    setDraft("");
    setError("");
    setBusy(true);
    try {
      const answer = await ask(asked, claimId);
      if (mine === conversation.current) setMessages([...asked, { role: "assistant", text: answer.text, answer }]);
    } catch (e) {
      if (mine !== conversation.current) return;
      setMessages(messages);
      setDraft(text);
      setError((e as Error).message || "Something went wrong");
    } finally {
      if (mine === conversation.current) setBusy(false);
    }
  }

  function clear() {
    conversation.current += 1;
    setMessages([]);
    setError("");
    setBusy(false);
    input.current?.focus();
  }

  // The answer that comes later is dropped. The question goes back to the box.
  function stop() {
    conversation.current += 1;
    setDraft(messages[messages.length - 1]?.text ?? "");
    setMessages(messages.slice(0, -1));
    setBusy(false);
    input.current?.focus();
  }

  // On a narrow window the panel covers the page, so following a link closes it.
  const onFollow = () => {
    if (!window.matchMedia?.("(max-width: 1099px)").matches) return;
    cameFrom.current = null;
    setOpen(false);
  };

  const fab = (
    <button ref={round} className="assistant-fab" aria-label="Ask a question" hidden={open} onClick={openAssistant}><Avatar /></button>
  );
  if (!open) return fab;

  return <>{fab}{createPortal(
    <aside className="assistant" role="dialog" aria-label="Assistant"
      onKeyDown={(e) => e.key === "Escape" && close()}>
      <header className="assistant-head">
        <Avatar />
        <h2>{messages[0]?.text ?? "New chat"}</h2>
        <button className="icon-btn" aria-label="New chat" disabled={messages.length === 0 && !error} onClick={clear}><Shape name="newChat" /></button>
        <button className="icon-btn" aria-label="Close" onClick={close}><Shape name="collapse" /></button>
      </header>

      <div className="assistant-log" ref={log} role="log" aria-live="polite" tabIndex={0} aria-label="Conversation">
        {messages.length === 0 && (
          <div className="assistant-examples">
            {(claimId ? EXAMPLES_FOR_CLAIM : EXAMPLES).map((q) => (
              <button key={q} className="assistant-example" onClick={() => void send(q)}>{q}</button>
            ))}
          </div>
        )}
        {messages.map((m, i) =>
          m.answer ? (
            <div key={i} className="assistant-answer">
              <AnswerText text={m.text} links={m.answer.links} onFollow={onFollow} />
              {m.answer.sources.length > 0 && (
                <p className="assistant-sources">
                  <span>Sources</span>
                  {m.answer.sources.map((s) =>
                    s.kind === "search" || s.kind === "authorization"
                      ? <span key={s.kind + s.id}>{s.label}</span>
                      : <RefLink key={s.kind + s.id} to={s} onFollow={onFollow} />,
                  )}
                </p>
              )}
            </div>
          ) : <p key={i} className="assistant-question">{m.text}</p>,
        )}
        {busy && <p className="assistant-busy" role="status">Looking up…</p>}
        {error && <p className="assistant-error" role="alert"><Icon name="alert" /> {error}</p>}
      </div>

      <form className="assistant-form" onSubmit={(e) => { e.preventDefault(); void send(draft); }}>
        <textarea ref={input} rows={1} maxLength={2000} value={draft} aria-label="Question"
          placeholder="Ask a question" onChange={(e) => setDraft(e.target.value)}
          onKeyDown={(e) => {
            if (e.key === "Enter" && !e.shiftKey && !e.nativeEvent.isComposing) {
              e.preventDefault();
              void send(draft);
            }
          }} />
        <div className="assistant-form-foot">
          {claimId && <span className="assistant-context">{claimId}</span>}
          {busy
            ? <button type="button" className="assistant-send" aria-label="Stop" onClick={stop}><span className="assistant-stop" /></button>
            : <button className="assistant-send" aria-label="Send" disabled={!draft.trim()}><Shape name="up" /></button>}
        </div>
      </form>
    </aside>,
    document.body,
  )}</>;
}
