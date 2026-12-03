import { useQuery } from "@tanstack/react-query";
import { Link, useParams } from "react-router-dom";
import { getProduct } from "./api";

export default function ProductViewPage() {
  const { id = "" } = useParams();
  const { data: p, isLoading, isError } = useQuery({ queryKey: ["product", id], queryFn: () => getProduct(id) });
  const rows: [string, string | number][] = p ? [
    ["ID", p.id], ["Category", p.category], ["Price", `$${p.price}`], ["Quantity", `${p.quantity} pcs`], ["Stock level", { available: "Available stock", low: "Low Stock", out: "Out of Stock" }[p.stock_level]],
    ["Warehouse", p.warehouse], ["Seller", p.seller], ["Last Updated", new Date(p.updated_at).toLocaleDateString("en-GB", { day: "numeric", month: "long", year: "numeric" })], ["Status", p.status],
  ] : [];
  return (
    <section className="rounded-2xl bg-white p-6 shadow-sm">
      <div className="flex items-center justify-between">
        <h1 className="text-lg font-bold text-slate-900">{p?.name ?? "Product"}</h1>
        <Link to="/products/stock" className="btn-outline">Back to Stock Products</Link>
      </div>
      {isLoading && <p className="mt-6 text-sm text-slate-500">Loading…</p>}
      {isError && <p role="alert" className="mt-6 rounded-lg bg-red-50 p-3 text-sm text-red-700">This product could not be found.</p>}
      <dl className="mt-6 grid max-w-3xl gap-x-8 gap-y-4 sm:grid-cols-2">
        {rows.map(([k, val]) => <div key={k} className="border-b border-slate-100 pb-3"><dt className="text-xs text-slate-500">{k}</dt><dd className="mt-0.5 text-sm font-semibold text-slate-900">{val}</dd></div>)}
      </dl>
    </section>);
}
