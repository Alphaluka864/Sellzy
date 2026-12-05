import { useQuery } from "@tanstack/react-query";
import { Link } from "react-router-dom";
import { CartesianGrid, Line, LineChart, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts";
import { Box, CircleDollarSign, PackageMinus, ShoppingBag } from "lucide-react";
import { fmtDate, Tag } from "@/components/DataListPage";
import { tone } from "@/features/orders/OrdersPage";
import { getDashboard } from "./api";

const money = (n: number) => `$${n.toLocaleString("en-US")}`;
const card = "rounded-2xl bg-white p-5 shadow-sm";

export default function DashboardPage() {
  const q = useQuery({ queryKey: ["dashboard"], queryFn: getDashboard });
  const d = q.data;
  const cards = [
    { l: "Total Revenue", v: d && money(d.summary.revenue), bg: "bg-card-blue", I: CircleDollarSign }, { l: "Total Orders", v: d?.summary.orders, bg: "bg-card-yellow", I: ShoppingBag },
    { l: "Total Products", v: d?.summary.products, bg: "bg-card-green", I: Box }, { l: "Low Stock Products", v: d?.summary.low_stock, bg: "bg-card-pink", I: PackageMinus },
  ];
  return (
    <div className="space-y-4">
      <section className={card}>
        <h1 className="mb-5 text-lg font-bold text-slate-900">Dashboard</h1>
        {q.isError && <p role="alert" className="mb-3 rounded-lg bg-red-50 p-3 text-sm text-red-700">Could not load the dashboard. Check that the API is running and that you are signed in.</p>}
        <div className="grid grid-cols-1 gap-4 sm:grid-cols-2 xl:grid-cols-4">
          {cards.map(({ l, v, bg, I }) => <div key={l} className={`flex items-center gap-4 rounded-xl p-4 ${bg}`}>
            <span className="grid h-[50px] w-[50px] place-items-center rounded-full bg-white"><I size={24} strokeWidth={1.5} /></span>
            <div><p className="text-xs font-semibold text-slate-800">{l}</p><p className="text-[26px] font-bold leading-tight text-slate-900">{v ?? "—"}</p></div></div>)}
        </div>
        <p className="mt-4 flex flex-wrap gap-x-4 gap-y-1 text-xs text-slate-600" aria-label="Inventory projection status">
          {(["verified", "missing", "quarantined", "unreconciled"] as const).map((status) => (
            <span key={status}>{status[0].toUpperCase() + status.slice(1)}: {d?.summary.inventory_status[status] ?? "—"}</span>
          ))}
        </p>
      </section>
      <section className={card}>
        <div className="mb-2 flex items-center justify-between"><h2 className="text-sm font-bold text-slate-900">Revenue this week</h2><Link to="/reports/sales" className="text-xs font-semibold text-brand">Full sales report</Link></div>
        <div className="h-64" role="img" aria-label="Line chart of revenue this week"><ResponsiveContainer width="100%" height="100%"><LineChart data={d?.revenue_series ?? []}>
          <CartesianGrid strokeDasharray="3 3" vertical={false} stroke="#e2e8f0" /><XAxis dataKey="label" tickLine={false} fontSize={12} /><YAxis tickFormatter={(v) => `$${v / 1000}k`} tickLine={false} axisLine={false} fontSize={12} />
          <Tooltip formatter={(v: number) => [money(v), "Revenue"]} /><Line type="monotone" dataKey="revenue" stroke="#0A7A6F" strokeWidth={2.5} dot={{ r: 3 }} /></LineChart></ResponsiveContainer></div>
      </section>
      <div className="grid gap-4 xl:grid-cols-[3fr_2fr]">
        <section className={`${card} overflow-x-auto`}>
          <div className="mb-3 flex items-center justify-between"><h2 className="text-sm font-bold text-slate-900">Recent orders</h2><Link to="/orders" className="text-xs font-semibold text-brand">View all</Link></div>
          <table className="w-full min-w-[460px] text-left text-[13px]"><thead><tr className="bg-slate-100 text-slate-700">{["Order", "Customer", "Total", "Date", "Status"].map((h, i) => <th key={h} className={`px-3 py-2.5 font-semibold ${i === 0 ? "rounded-l" : ""} ${i === 4 ? "rounded-r" : ""}`}>{h}</th>)}</tr></thead>
            <tbody>{d?.recent_orders.map((o) => <tr key={o.id} className="border-b border-slate-100"><td className="px-3 py-3"><Link to={`/orders/${o.id.replace("#", "")}`} className="font-semibold text-brand">{o.id}</Link></td><td className="px-3">{o.customer}</td><td className="px-3">${o.total}</td><td className="whitespace-nowrap px-3">{fmtDate(o.created_at)}</td><td className="px-3"><Tag text={o.status} cls={tone[o.status]} /></td></tr>)}</tbody></table>
          {d?.recent_orders.length === 0 && <p className="py-8 text-center text-sm text-slate-500">No orders yet.</p>}
        </section>
        <section className={card}>
          <div className="mb-3 flex items-center justify-between"><h2 className="text-sm font-bold text-slate-900">Low stock</h2><Link to="/products/stock" className="text-xs font-semibold text-brand">View all</Link></div>
          <ul>{d?.low_stock.map((p) => <li key={p.id} className="flex items-center justify-between border-b border-slate-100 py-3 text-[13px]"><span>{p.name} <span className="text-slate-400">{p.id}</span></span><Tag text={`${p.quantity} pcs`} cls="bg-amber-100 text-amber-800" /></li>)}</ul>
          {d?.low_stock.length === 0 && <p className="py-8 text-center text-sm text-slate-500">Nothing is running low.</p>}
        </section>
      </div>
    </div>);
}
