import { useEffect, useState } from "react";
import { useQuery, keepPreviousData } from "@tanstack/react-query";
import { ChevronDown, Search } from "lucide-react";
import { useNavigate, useSearchParams } from "react-router-dom";
import { downloadStock, getCategories, getStock, getSummary, type Filters } from "./api";
import SummaryCards from "./SummaryCards";
import StockTable from "./StockTable";
import Pagination from "./Pagination";

const OPTIONS: Record<string, { label: string; opts: [string, string][] }> = {
  category: { label: "Category", opts: [["Fashion", "Fashion"], ["Electronics", "Electronics"], ["Home", "Home"]] },
  status: { label: "Status", opts: [["Published", "Published"], ["Draft", "Draft"]] },
  stock_range: { label: "Stock Range", opts: [["0", "Out of stock"], ["1-20", "1 – 20"], ["21-100", "21 – 100"], ["101+", "101+"]] },
};
const init: Filters = { page: 1, page_size: 10, search: "", category: "", status: "", stock_range: "", date: "" };

export function Pill({ label, value, onChange, children }: { label: string; value: string; onChange: (v: string) => void; children: React.ReactNode }) {
  return (
    <label className="relative">
      <select value={value} onChange={(e) => onChange(e.target.value)} aria-label={label}
        className="h-9 cursor-pointer appearance-none rounded-full border border-slate-200 bg-white pl-4 pr-9 text-xs font-medium outline-none focus:border-brand">
        <option value="">{label}</option>{children}
      </select>
      <ChevronDown size={14} className="pointer-events-none absolute right-3 top-1/2 -translate-y-1/2" />
    </label>);
}

export default function StockPage() {
  const nav = useNavigate();
  const [params] = useSearchParams();
  const urlSearch = params.get("search") ?? "";
  const [f, setF] = useState<Filters>({ ...init, search: urlSearch });
  useEffect(() => { setF((o) => ({ ...o, page: 1, search: urlSearch })); }, [urlSearch]);
  const [selected, setSelected] = useState<Set<number>>(new Set());
  const set = (p: Partial<Filters>) => { setF((o) => ({ ...o, page: 1, ...p })); setSelected(new Set()); };
  const cats = useQuery({ queryKey: ["categories"], queryFn: getCategories });
  const summary = useQuery({ queryKey: ["stock-summary"], queryFn: getSummary });
  const list = useQuery({ queryKey: ["stock", f], queryFn: () => getStock(f), placeholderData: keepPreviousData });
  const rows = list.data?.items ?? [];

  return (
    <section className="rounded-2xl bg-white p-5 shadow-sm">
      <div className="mb-5 flex items-center justify-between">
        <h1 className="text-lg font-bold text-slate-900">Stock Products</h1>
        <div className="flex gap-3">
          <button className="btn-outline" onClick={() => downloadStock(f)}>Download</button>
          <button className="btn-primary" onClick={() => nav("/products/stock/new")}>Add Stock</button>
        </div>
      </div>
      <SummaryCards data={summary.data} />
      <div className="mb-4 mt-5 flex flex-wrap items-center justify-between gap-3">
        <label className="relative w-[220px]">
          <Search size={15} className="absolute left-3 top-1/2 -translate-y-1/2 text-slate-500" />
          <input value={f.search} onChange={(e) => set({ search: e.target.value })} placeholder="Search..."
            className="h-9 w-full rounded-full border border-slate-200 bg-slate-50 pl-9 pr-3 text-sm outline-none focus:border-brand" />
        </label>
        <div className="flex flex-wrap gap-2.5">
          {(Object.keys(OPTIONS) as (keyof typeof OPTIONS)[]).map((k) => (
            <Pill key={k} label={OPTIONS[k].label} value={f[k as keyof Filters] as string} onChange={(v) => set({ [k]: v } as Partial<Filters>)}>
              {(k === "category" ? (cats.data ?? []).map((c) => [c, c] as [string, string]) : OPTIONS[k].opts).map(([v, l]) => <option key={v} value={v}>{l}</option>)}
            </Pill>))}
          <label className="relative"><input type="date" value={f.date} onChange={(e) => set({ date: e.target.value })} aria-label="Date"
            className="h-9 rounded-full border border-slate-200 bg-white px-4 text-xs font-medium outline-none focus:border-brand" /></label>
        </div>
      </div>
      {list.isError && <p role="alert" className="mb-3 rounded-lg bg-red-50 p-3 text-sm text-red-700">Could not load stock products. Check that the API is running at your VITE_API_URL and that you are signed in.</p>}
      <div className={list.isFetching ? "opacity-60 transition-opacity" : ""}>
        <StockTable rows={rows} selected={selected} onToggleAll={() => setSelected(selected.size === rows.length ? new Set() : new Set(rows.map((_, i) => i)))}
          onToggle={(i) => setSelected((s) => { const n = new Set(s); n.has(i) ? n.delete(i) : n.add(i); return n; })} />
      </div>
      <Pagination page={f.page} pages={list.data?.pages ?? 1} onChange={(page) => { setF({ ...f, page }); setSelected(new Set()); }} />
    </section>);
}
