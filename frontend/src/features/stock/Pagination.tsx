import { ChevronLeft, ChevronRight } from "lucide-react";

function window_(page: number, pages: number): (number | "…")[] {
  if (pages <= 6) return Array.from({ length: pages }, (_, i) => i + 1);
  if (page <= 3) return [1, 2, 3, "…", pages];
  if (page >= pages - 2) return [1, "…", pages - 2, pages - 1, pages];
  return [1, "…", page - 1, page, page + 1, "…", pages];
}
export default function Pagination({ page, pages, onChange }: { page: number; pages: number; onChange: (p: number) => void }) {
  const nav = "grid h-8 w-8 place-items-center rounded-full disabled:opacity-40";
  return (
    <nav className="flex items-center justify-end gap-2 py-5 pr-8 text-sm" aria-label="Pagination">
      <button className={nav} disabled={page <= 1} onClick={() => onChange(page - 1)} aria-label="Previous page"><ChevronLeft size={16} /></button>
      {window_(page, pages).map((p, i) => p === "…" ? <span key={i} className="px-1 text-slate-500">…</span> :
        <button key={i} onClick={() => onChange(p)} aria-current={p === page ? "page" : undefined}
          className={`${nav} w-9 ${p === page ? "bg-brand-soft font-semibold text-slate-900" : "hover:bg-slate-100"}`}>{p}</button>)}
      <button className={nav} disabled={page >= pages} onClick={() => onChange(page + 1)} aria-label="Next page"><ChevronRight size={16} /></button>
    </nav>);
}
