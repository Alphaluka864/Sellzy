import { useEffect, useRef, useState, type ReactNode } from "react";

// Button + popover that closes on outside click or Escape.
export default function Dropdown({ button, label, children, width = "w-80" }: { button: ReactNode; label: string; children: (close: () => void) => ReactNode; width?: string }) {
  const [open, setOpen] = useState(false);
  const ref = useRef<HTMLDivElement>(null);
  useEffect(() => {
    if (!open) return;
    const away = (e: MouseEvent) => { if (!ref.current?.contains(e.target as Node)) setOpen(false); };
    const esc = (e: KeyboardEvent) => e.key === "Escape" && setOpen(false);
    document.addEventListener("mousedown", away); document.addEventListener("keydown", esc);
    return () => { document.removeEventListener("mousedown", away); document.removeEventListener("keydown", esc); };
  }, [open]);
  return (
    <div ref={ref} className="relative">
      <button onClick={() => setOpen(!open)} aria-label={label} aria-expanded={open} className="flex items-center">{button}</button>
      {open && <div className={`absolute right-0 top-10 z-30 ${width} rounded-xl border border-slate-200 bg-white p-1.5 shadow-lg`}>{children(() => setOpen(false))}</div>}
    </div>);
}
