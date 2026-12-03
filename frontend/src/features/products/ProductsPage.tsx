import { useState } from "react";
import { useQuery, keepPreviousData } from "@tanstack/react-query";
import { Search } from "lucide-react";
import { getCategories, getProducts, type Filters } from "@/features/stock/api";
import StockTable from "@/features/stock/StockTable";
import Pagination from "@/features/stock/Pagination";
import { Pill } from "@/features/stock/StockPage";

const init: Filters = { page: 1, page_size: 10, search: "", category: "", status: "", stock_range: "", date: "" };

export default function ProductsPage({ scope, title }: { scope: "all" | "draft"; title: string }) {
  const [f, setF] = useState<Filters>(init);
  const [selected, setSelected] = useState<Set<number>>(new Set());
  const set = (p: Partial<Filters>) => { setF((o) => ({ ...o, page: 1, ...p })); setSelected(new Set()); };
  const cats = useQuery({ queryKey: ["categories"], queryFn: getCategories });
  const list = useQuery({ queryKey: ["products", scope, f], queryFn: () => getProducts(f, scope), placeholderData: keepPreviousData });
  const rows = list.data?.items ?? [];

  return (
    <section className="rounded-2xl bg-white p-5 shadow-sm">
      <h1 className="mb-5 text-lg font-bold text-slate-900">{title}</h1>
      <div className="mb-4 flex flex-wrap items-center justify-between gap-3">
        <label className="relative w-[220px]">
          <Search size={15} className="absolute left-3 top-1/2 -translate-y-1/2 text-slate-500" />
          <input value={f.search} onChange={(e) => set({ search: e.target.value })} placeholder="Search..." aria-label={`Search ${title}`}
            className="h-9 w-full rounded-full border border-slate-200 bg-slate-50 pl-9 pr-3 text-sm outline-none focus:border-brand" />
        </label>
        <div className="flex flex-wrap gap-2.5">
          <Pill label="Category" value={f.category} onChange={(v) => set({ category: v })}>{cats.data?.map((c) => <option key={c}>{c}</option>)}</Pill>
          {scope === "all" && <Pill label="Status" value={f.status} onChange={(v) => set({ status: v })}><option>Published</option><option>Draft</option></Pill>}
          <input type="date" value={f.date} onChange={(e) => set({ date: e.target.value })} aria-label="Date"
            className="h-9 rounded-full border border-slate-200 bg-white px-4 text-xs font-medium outline-none focus:border-brand" />
        </div>
      </div>
      {list.isError && <p role="alert" className="mb-3 rounded-lg bg-red-50 p-3 text-sm text-red-700">Could not load products. Check that the API is running and that you are signed in.</p>}
      <div className={list.isFetching ? "opacity-60 transition-opacity" : ""}>
        <StockTable rows={rows} selected={selected} onToggleAll={() => setSelected(selected.size === rows.length ? new Set() : new Set(rows.map((_, i) => i)))}
          onToggle={(i) => setSelected((s) => { const n = new Set(s); n.has(i) ? n.delete(i) : n.add(i); return n; })} />
      </div>
      <Pagination page={f.page} pages={list.data?.pages ?? 1} onChange={(page) => { setF({ ...f, page }); setSelected(new Set()); }} />
    </section>);
}
