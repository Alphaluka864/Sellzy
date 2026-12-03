import { useState, type ReactNode } from "react";
import { keepPreviousData, useQuery } from "@tanstack/react-query";
import { Search } from "lucide-react";
import Pagination from "@/features/stock/Pagination";
import { Pill } from "@/features/stock/StockPage";

export type ListResult<T> = { items: T[]; total: number; pages: number };
export type ListParams = { page: number; page_size: number; search: string; date: string; [k: string]: string | number };
export type Column<T> = { header: string; cell: (row: T) => ReactNode };
export type FilterDef = { key: string; label: string; options: string[] };
type Props<T> = { title: string; queryKey: string; fetcher: (p: ListParams) => Promise<ListResult<T>>; columns: Column<T>[]; filters?: FilterDef[]; dateFilter?: boolean; actions?: ReactNode };

// Config-driven list page: title, search, dropdown filters, optional date, table, pagination, loading/error/empty states.
export default function DataListPage<T>({ title, queryKey, fetcher, columns, filters = [], dateFilter = true, actions }: Props<T>) {
  const [p, setP] = useState<ListParams>({ page: 1, page_size: 10, search: "", date: "" });
  const set = (x: Partial<ListParams>) => setP((o) => ({ ...o, page: 1, ...x }));
  const list = useQuery({ queryKey: [queryKey, p], queryFn: () => fetcher(p), placeholderData: keepPreviousData });
  const rows = list.data?.items ?? [];
  return (
    <section className="rounded-2xl bg-white p-5 shadow-sm">
      <div className="mb-5 flex items-center justify-between"><h1 className="text-lg font-bold text-slate-900">{title}</h1>{actions}</div>
      <div className="mb-4 flex flex-wrap items-center justify-between gap-3">
        <label className="relative w-[220px]"><Search size={15} className="absolute left-3 top-1/2 -translate-y-1/2 text-slate-500" />
          <input value={p.search} onChange={(e) => set({ search: e.target.value })} placeholder="Search..." aria-label={`Search ${title}`}
            className="h-9 w-full rounded-full border border-slate-200 bg-slate-50 pl-9 pr-3 text-sm outline-none focus:border-brand" /></label>
        <div className="flex flex-wrap gap-2.5">
          {filters.map((f) => <Pill key={f.key} label={f.label} value={String(p[f.key] ?? "")} onChange={(v) => set({ [f.key]: v })}>{f.options.map((o) => <option key={o}>{o}</option>)}</Pill>)}
          {dateFilter && <input type="date" value={p.date} onChange={(e) => set({ date: e.target.value })} aria-label="Date" className="h-9 rounded-full border border-slate-200 bg-white px-4 text-xs font-medium outline-none focus:border-brand" />}
        </div>
      </div>
      {list.isError && <p role="alert" className="mb-3 rounded-lg bg-red-50 p-3 text-sm text-red-700">Could not load {title.toLowerCase()}. Check that the API is running and that you are signed in.</p>}
      <div className={`overflow-x-auto ${list.isFetching ? "opacity-60 transition-opacity" : ""}`}>
        <table className="w-full min-w-[820px] text-left text-[13px]">
          <thead><tr className="bg-slate-100 text-slate-700">{columns.map((c, i) => <th key={c.header} className={`px-3 py-3 font-semibold ${i === 0 ? "rounded-l" : ""} ${i === columns.length - 1 ? "rounded-r" : ""}`}>{c.header}</th>)}</tr></thead>
          <tbody>{rows.map((r, i) => <tr key={i} className="border-b border-slate-100">{columns.map((c, j) => <td key={j} className={`px-3 ${j === 0 ? "py-3.5" : ""}`}>{c.cell(r)}</td>)}</tr>)}</tbody>
        </table>
        {rows.length === 0 && !list.isLoading && <p className="py-16 text-center text-slate-500">Nothing matches these filters.</p>}
      </div>
      <Pagination page={p.page} pages={list.data?.pages ?? 1} onChange={(page) => setP({ ...p, page })} />
    </section>);
}

export const fmtDate = (s: string) => new Date(s).toLocaleDateString("en-GB", { day: "numeric", month: "short", year: "numeric" });
export const Tag = ({ text, cls }: { text: string; cls: string }) => <span className={`rounded-md px-2 py-0.5 text-[11px] font-semibold ${cls}`}>{text}</span>;
