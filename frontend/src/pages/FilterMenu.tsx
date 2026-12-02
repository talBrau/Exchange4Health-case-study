import { useEffect, useRef, useState, type ReactNode } from "react";
import { Icon } from "../components/Icon";

// The filters, behind one button. They stay in the page while closed, only hidden.
export function FilterMenu({ active, children }: { active: number; children: ReactNode }) {
  const [open, setOpen] = useState(false);
  const root = useRef<HTMLDivElement>(null);

  useEffect(() => {
    if (!open) return;
    const outside = (e: PointerEvent) => {
      if (!root.current?.contains(e.target as Node)) setOpen(false);
    };
    document.addEventListener("pointerdown", outside);
    return () => document.removeEventListener("pointerdown", outside);
  }, [open]);

  return (
    <div className="filter-menu" ref={root} onKeyDown={(e) => e.key === "Escape" && setOpen(false)}>
      <button className="btn filter-btn" aria-label={active ? `Filters, ${active} applied` : "Filters"} aria-expanded={open} onClick={() => setOpen(!open)}>
        <Icon name="filter" />
        {active > 0 && <span className="count">{active}</span>}
      </button>
      <div className="filter-pop" hidden={!open}>{children}</div>
    </div>
  );
}
