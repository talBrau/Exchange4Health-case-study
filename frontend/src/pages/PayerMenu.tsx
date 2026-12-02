import { useEffect, useRef, useState } from "react";
import type { PayerSummary } from "../api/types";
import { Icon } from "../components/Icon";

// The payer's name is the page title, and opens the list of payers.
export function PayerMenu({ payers, selected, onSelect }: {
  payers: PayerSummary[];
  selected: string;
  onSelect: (id: string) => void;
}) {
  const [open, setOpen] = useState(false);
  const root = useRef<HTMLDivElement>(null);
  const title = useRef<HTMLButtonElement>(null);

  useEffect(() => {
    if (!open) return;
    const outside = (e: PointerEvent) => {
      if (!root.current?.contains(e.target as Node)) setOpen(false);
    };
    document.addEventListener("pointerdown", outside);
    return () => document.removeEventListener("pointerdown", outside);
  }, [open]);

  const close = () => {
    setOpen(false);
    title.current?.focus();
  };

  return (
    <div className="payer-menu" ref={root} onKeyDown={(e) => e.key === "Escape" && close()}>
      <button ref={title} className="payer-title" aria-expanded={open} onClick={() => setOpen(!open)}>
        {payers.find((p) => p.id === selected)?.name ?? "Choose payer"}
        <Icon name="down" small />
      </button>
      {open && (
        <div className="payer-pop" role="group" aria-label="Payer">
          {payers.map((p) => (
            <button key={p.id} className="payer-item" aria-pressed={p.id === selected} onClick={() => { onSelect(p.id); close(); }}>
              <span className="grow">{p.name}</span>
              {p.pending_count > 0 && <span className="count" aria-label={`${p.pending_count} pending`}>{p.pending_count}</span>}
              {p.id === selected && <Icon name="check" />}
            </button>
          ))}
        </div>
      )}
    </div>
  );
}
