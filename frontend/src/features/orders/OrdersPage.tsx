import { useEffect, useState } from "react";
import { keepPreviousData, useQuery } from "@tanstack/react-query";
import { Link, useSearchParams } from "react-router-dom";
import { Search } from "lucide-react";
import Pagination from "@/features/stock/Pagination";
import { Pill } from "@/features/stock/StockPage";
import { getOrders, STATUSES, type OrderFilters, type OrderStatus } from "./api";

export const tone: Record<OrderStatus, string> = {
  Pending: "bg-amber-100 text-amber-800", Processing: "bg-sky-100 text-sky-800", Shipped: "bg-indigo-100 text-indigo-800",
  Delivered: "bg-brand-soft text-brand-dark", Cancelled: "bg-red-100 text-red-700",
};
const init: OrderFilters = { page: 1, page_size: 10, search: "", status: "", date: "" };

export default function OrdersPage() {
  const [params] = useSearchParams();
  const fromProduct = params.get("product") ?? "";
  const [f, setF] = useState<OrderFilters>({ ...init, search: fromProduct });
  useEffect(() => { setF((o) => ({ ...o, page: 1, search: fromProduct })); }, [fromProduct]);
  const set = (p: Partial<OrderFilters>) => setF((o) => ({ ...o, page: 1, ...p }));
  const list = useQuery({ queryKey: ["orders", f], queryFn: () => getOrders(f), placeholderData: keepPreviousData });
  const rows = list.data?.items ?? [];

  return (
    <section className="rounded-2xl bg-white p-5 shadow-sm">
      <h1 className="mb-5 text-lg font-bold text-slate-900">Orders</h1>
      <div className="mb-4 flex flex-wrap items-center justify-between gap-3">
        <label className="relative w-[220px]"><Search size={15} className="absolute left-3 top-1/2 -translate-y-1/2 text-slate-500" />
          <input value={f.search} onChange={(e) => set({ search: e.target.value })} placeholder="Search..." aria-label="Search orders"
            className="h-9 w-full rounded-full border border-slate-200 bg-slate-50 pl-9 pr-3 text-sm outline-none focus:border-brand" /></label>
        <div className="flex gap-2.5">
          <Pill label="Status" value={f.status} onChange={(v) => set({ status: v })}>{STATUSES.map((s) => <option key={s}>{s}</option>)}</Pill>
          <input type="date" value={f.date} onChange={(e) => set({ date: e.target.value })} aria-label="Date" className="h-9 rounded-full border border-slate-200 bg-white px-4 text-xs font-medium outline-none focus:border-brand" />
        </div>
      </div>
      {list.isError && <p role="alert" className="mb-3 rounded-lg bg-red-50 p-3 text-sm text-red-700">Could not load orders. Check that the API is running and that you are signed in.</p>}
      <div className={`overflow-x-auto ${list.isFetching ? "opacity-60" : ""}`}>
        <table className="w-full min-w-[820px] text-left text-[13px]">
          <thead><tr className="bg-slate-100 text-slate-700">{["Order ID", "Customer", "Items", "Total", "Payment", "Date", "Status", "Action"].map((h, i) => <th key={h} className={`px-3 py-3 font-semibold ${i === 0 ? "rounded-l" : ""} ${i === 7 ? "rounded-r text-center" : ""}`}>{h}</th>)}</tr></thead>
          <tbody>{rows.map((o) => (
            <tr key={o.id} className="border-b border-slate-100">
              <td className="px-3 py-3.5">{o.id}</td><td className="px-3">{o.customer}</td><td className="px-3">{o.items_count}</td><td className="px-3">${o.total}</td><td className="px-3">{o.payment}</td>
              <td className="whitespace-nowrap px-3">{new Date(o.created_at).toLocaleDateString("en-GB", { day: "numeric", month: "short", year: "numeric" })}</td>
              <td className="px-3"><span className={`rounded-md px-2 py-0.5 text-[11px] font-semibold ${tone[o.status]}`}>{o.status}</span></td>
              <td className="px-3 text-center"><Link to={`/orders/${o.id.replace("#", "")}`} className="btn-outline !py-1.5">View</Link></td>
            </tr>))}</tbody>
        </table>
        {rows.length === 0 && <p className="py-16 text-center text-slate-500">No orders match these filters.</p>}
      </div>
      <Pagination page={f.page} pages={list.data?.pages ?? 1} onChange={(page) => setF({ ...f, page })} />
    </section>);
}
