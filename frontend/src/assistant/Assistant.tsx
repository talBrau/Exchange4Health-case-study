import { useEffect, useRef, useState } from "react";
import { createPortal } from "react-dom";
import { useLocation } from "react-router-dom";
import { Icon } from "../components/Icon";
import { AnswerText, RefLink } from "./AnswerText";
import { ask, onOpenAssistant, openAssistant, type Message } from "./ask";
import "./assistant.css";

const EXAMPLES = ["Which claims will likely be denied?", "Why would C020691 be denied?", "Which claims have a suggested fix?"];
const EXAMPLES_FOR_CLAIM = ["Why would this claim be denied?", "How do I fix it?", "Write a message to the coordinator"];

export function AssistantButton({ label = true, className = "btn" }: { label?: boolean; className?: string }) {
  return (
    <button className={className} onClick={openAssistant} aria-label={label ? undefined : "Ask AI"}>
      <Icon name="spark" />{label && <span className="label">Ask AI</span>}
    </button>
  );
}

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
  const cameFrom = useRef<Element | null>(null);
  // Goes up on clear, so an answer to a cleared question is dropped.
  const conversation = useRef(0);

  useEffect(() => onOpenAssistant(() => {
    cameFrom.current = document.activeElement;
    setOpen(true);
    input.current?.focus();
  }), []);
  useEffect(() => {
    if (open) input.current?.focus();
  }, [open]);
  useEffect(() => {
    log.current?.lastElementChild?.scrollIntoView?.({ block: "nearest" });
  }, [messages, busy, error, open]);

  if (!open) return null;

  function close() {
    setOpen(false);
    if (cameFrom.current instanceof HTMLElement) cameFrom.current.focus();
  }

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

  // On a narrow window the panel covers the page, so following a link closes it.
  const onFollow = () => {
    if (window.matchMedia?.("(max-width: 1099px)").matches) setOpen(false);
  };

  return createPortal(
    <aside className="assistant" role="dialog" aria-label="Assistant"
      onKeyDown={(e) => e.key === "Escape" && close()}>
      <header className="assistant-head">
        <span className="badge badge-info"><Icon name="spark" small />AI</span>
        <h2>Assistant</h2>
        {messages.length > 0 && <button className="link-btn" onClick={clear}>Clear</button>}
        <button className="icon-btn" aria-label="Close assistant" onClick={close}><Icon name="close" /></button>
      </header>

      <div className="assistant-log" ref={log} role="log" aria-live="polite" tabIndex={0} aria-label="Conversation">
        {messages.length === 0 && (
          <div className="assistant-examples">
            {(claimId ? EXAMPLES_FOR_CLAIM : EXAMPLES).map((q) => (
              <button key={q} className="btn" onClick={() => void send(q)}>{q}</button>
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
        {busy && <p className="assistant-busy" role="status"><span className="spinner" aria-hidden="true" /> Looking up…</p>}
        {error && <p className="assistant-error" role="alert"><Icon name="alert" /> {error}</p>}
      </div>

      <form className="assistant-form" onSubmit={(e) => { e.preventDefault(); void send(draft); }}>
        {claimId && <span className="muted">About {claimId}</span>}
        <div className="row-actions">
          <textarea ref={input} className="input" rows={1} maxLength={2000} value={draft} aria-label="Question"
            placeholder="Ask a question" onChange={(e) => setDraft(e.target.value)}
            onKeyDown={(e) => {
              if (e.key === "Enter" && !e.shiftKey && !e.nativeEvent.isComposing) {
                e.preventDefault();
                void send(draft);
              }
            }} />
          <button className="btn btn-primary" aria-label="Send" disabled={busy || !draft.trim()}><Icon name="send" /></button>
        </div>
      </form>
    </aside>,
    document.body,
  );
}
