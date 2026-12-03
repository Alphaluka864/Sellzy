import { useState } from "react";
import { useQuery, keepPreviousData } from "@tanstack/react-query";
import { Bar, BarChart, CartesianGrid, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts";
import { CircleDollarSign, Package, Receipt, ShoppingBag } from "lucide-react";
import { exportSales, getSales, type ReportParams } from "./api";

const iso = (d: Date) => d.toISOString().slice(0, 10);
const today = new Date(); const start = new Date(); start.setDate(today.getDate() - 29);
const money = (n: number) => `$${n.toLocaleString("en-US")}`;
const dateBox = "h-9 rounded-full border border-slate-200 bg-white px-4 text-xs font-medium outline-none focus:border-brand";

export default function SalesReportsPage() {
  const [p, setP] = useState<ReportParams>({ from: iso(start), to: iso(today), group_by: "day" });
  const [exporting, setExporting] = useState(false); const [exportErr, setExportErr] = useState(false);
  const q = useQuery({ queryKey: ["sales-report", p], queryFn: () => getSales(p), placeholderData: keepPreviousData, enabled: p.from <= p.to });
  const d = q.data;
  const cards = [
    { l: "Total Revenue", v: d && money(d.summary.revenue), bg: "bg-card-blue", I: CircleDollarSign }, { l: "Orders", v: d?.summary.orders, bg: "bg-card-yellow", I: ShoppingBag },
    { l: "Avg. Order Value", v: d && money(d.summary.avg_order_value), bg: "bg-card-green", I: Receipt }, { l: "Units Sold", v: d?.summary.units, bg: "bg-card-pink", I: Package },
  ];
  async function download() { setExporting(true); setExportErr(false); try { await exportSales(p); } catch { setExportErr(true); } finally { setExporting(false); } }

  return (
    <section className="rounded-2xl bg-white p-5 shadow-sm">
      <div className="mb-5 flex flex-wrap items-center justify-between gap-3">
        <h1 className="text-lg font-bold text-slate-900">Sales reports</h1>
        <div className="flex flex-wrap items-center gap-2.5">
          <input type="date" value={p.from} max={p.to} onChange={(e) => setP({ ...p, from: e.target.value })} aria-label="From date" className={dateBox} />
          <input type="date" value={p.to} min={p.from} onChange={(e) => setP({ ...p, to: e.target.value })} aria-label="To date" className={dateBox} />
          <select value={p.group_by} onChange={(e) => setP({ ...p, group_by: e.target.value as ReportParams["group_by"] })} aria-label="Group by" className={`${dateBox} pr-8`}>
            <option value="day">By day</option><option value="week">By week</option><option value="month">By month</option></select>
          <button className="btn-outline" disabled={exporting} onClick={download}>{exporting ? "Preparing…" : "Download"}</button>
        </div>
      </div>
      {p.from > p.to && <p role="alert" className="mb-3 rounded-lg bg-amber-50 p-3 text-sm text-amber-800">The start date must be on or before the end date.</p>}
      {q.isError && <p role="alert" className="mb-3 rounded-lg bg-red-50 p-3 text-sm text-red-700">Could not load the report. Check that the API is running and that you are signed in.</p>}
      {exportErr && <p role="alert" className="mb-3 rounded-lg bg-red-50 p-3 text-sm text-red-700">The download failed. Try again.</p>}
      <div className="grid grid-cols-1 gap-4 sm:grid-cols-2 xl:grid-cols-4">
        {cards.map(({ l, v, bg, I }) => <div key={l} className={`flex items-center gap-4 rounded-xl p-4 ${bg}`}>
          <span className="grid h-[50px] w-[50px] place-items-center rounded-full bg-white"><I size={24} strokeWidth={1.5} /></span>
          <div><p className="text-xs font-semibold text-slate-800">{l}</p><p className="text-[26px] font-bold leading-tight text-slate-900">{v ?? "—"}</p></div></div>)}
      </div>
      <h2 className="mb-2 mt-8 text-sm font-bold text-slate-900">Revenue over time</h2>
      <div className={`h-72 ${q.isFetching ? "opacity-60" : ""}`} role="img" aria-label="Bar chart of revenue over the selected period">
        <ResponsiveContainer width="100%" height="100%"><BarChart data={d?.series ?? []}>
          <CartesianGrid strokeDasharray="3 3" vertical={false} stroke="#e2e8f0" /><XAxis dataKey="label" tickLine={false} fontSize={12} /><YAxis tickFormatter={(v) => `$${v / 1000}k`} tickLine={false} axisLine={false} fontSize={12} />
          <Tooltip formatter={(v: number) => [money(v), "Revenue"]} /><Bar dataKey="revenue" fill="#0A7A6F" radius={[4, 4, 0, 0]} /></BarChart></ResponsiveContainer>
      </div>
      <h2 className="mb-2 mt-8 text-sm font-bold text-slate-900">Top products</h2>
      <table className="w-full text-left text-[13px]"><thead><tr className="bg-slate-100 text-slate-700">{["Product", "Units sold", "Revenue"].map((h, i) => <th key={h} className={`px-3 py-3 font-semibold ${i === 0 ? "rounded-l" : ""} ${i === 2 ? "rounded-r" : ""}`}>{h}</th>)}</tr></thead>
        <tbody>{d?.top_products.map((t) => <tr key={t.name} className="border-b border-slate-100"><td className="px-3 py-3">{t.name}</td><td className="px-3">{t.units}</td><td className="px-3">{money(t.revenue)}</td></tr>)}</tbody></table>
    </section>);
}
