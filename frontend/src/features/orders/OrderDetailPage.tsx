import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Link, useParams } from "react-router-dom";
import { getOrder, setOrderStatus, STATUSES, type OrderStatus } from "./api";
import { tone } from "./OrdersPage";

export default function OrderDetailPage() {
  const { id = "" } = useParams();
  const qc = useQueryClient();
  const { data: o, isLoading, isError } = useQuery({ queryKey: ["order", id], queryFn: () => getOrder(id) });
  const upd = useMutation({ mutationFn: (s: OrderStatus) => setOrderStatus(id, s), onSuccess: () => { qc.invalidateQueries({ queryKey: ["order", id] }); qc.invalidateQueries({ queryKey: ["orders"] }); } });
  const info: [string, string][] = o ? [["Customer", o.customer], ["Payment", o.payment], ["Date", new Date(o.created_at).toLocaleDateString("en-GB", { day: "numeric", month: "long", year: "numeric" })], ["Total", `$${o.total}`]] : [];

  return (
    <section className="rounded-2xl bg-white p-6 shadow-sm">
      <div className="flex items-center justify-between">
        <h1 className="text-lg font-bold text-slate-900">Order #{id}</h1>
        <Link to="/orders" className="btn-outline">Back to Orders</Link>
      </div>
      {isLoading && <p className="mt-6 text-sm text-slate-500">Loading…</p>}
      {isError && <p role="alert" className="mt-6 rounded-lg bg-red-50 p-3 text-sm text-red-700">This order could not be found.</p>}
      {o && <>
        <dl className="mt-6 grid max-w-3xl gap-x-8 gap-y-4 sm:grid-cols-2">
          {info.map(([k, v]) => <div key={k} className="border-b border-slate-100 pb-3"><dt className="text-xs text-slate-500">{k}</dt><dd className="mt-0.5 text-sm font-semibold text-slate-900">{v}</dd></div>)}
          <div className="border-b border-slate-100 pb-3"><dt className="text-xs text-slate-500">Status</dt>
            <dd className="mt-1 flex items-center gap-3"><span className={`rounded-md px-2 py-0.5 text-[11px] font-semibold ${tone[o.status]}`}>{o.status}</span>
              <select value={o.status} disabled={upd.isPending} onChange={(e) => upd.mutate(e.target.value as OrderStatus)} aria-label="Change status" className="h-8 rounded-full border border-slate-200 bg-white px-3 text-xs font-medium">
                {STATUSES.map((s) => <option key={s}>{s}</option>)}</select></dd></div>
        </dl>
        {upd.isError && <p role="alert" className="mt-4 rounded-lg bg-red-50 p-3 text-sm text-red-700">Could not update the status. Try again.</p>}
        <h2 className="mb-2 mt-8 text-sm font-bold text-slate-900">Items</h2>
        <table className="w-full max-w-3xl text-left text-[13px]"><thead><tr className="bg-slate-100 text-slate-700">{["Product", "Quantity", "Price"].map((h) => <th key={h} className="px-3 py-3 font-semibold">{h}</th>)}</tr></thead>
          <tbody>{(o.items ?? []).map((it, i) => <tr key={i} className="border-b border-slate-100"><td className="px-3 py-3">{it.name}</td><td className="px-3">{it.quantity}</td><td className="px-3">${it.price}</td></tr>)}</tbody></table>
      </>}
    </section>);
}
