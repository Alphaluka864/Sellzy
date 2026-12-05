import { useNavigate } from "react-router-dom";
import { ImageIcon } from "lucide-react";
import type { StockLevel, StockRow } from "./api";

const badge: Record<StockLevel, { t: string; c: string }> = {
  available: { t: "Available stock", c: "border-green-600 bg-green-100 text-green-800" },
  low: { t: "Low Stock", c: "border-amber-500 bg-amber-400 text-slate-900" },
  out: { t: "Out of Stock", c: "border-red-700 bg-red-600 text-white" },
  unavailable: { t: "Inventory unavailable", c: "border-slate-400 bg-slate-100 text-slate-700" },
};
const inventoryState: Record<StockRow["inventory_status"], string> = {
  verified: "Verified",
  missing: "Missing inventory",
  quarantined: "Quarantined",
  unreconciled: "Unreconciled",
};
const stockBadge = (level: string) =>
  Object.prototype.hasOwnProperty.call(badge, level)
    ? badge[level as StockLevel]
    : badge.unavailable;
const inventoryStateLabel = (state: string) =>
  Object.prototype.hasOwnProperty.call(inventoryState, state)
    ? inventoryState[state as StockRow["inventory_status"]]
    : `Unknown (${state})`;
function StockLevelBadge({ level }: { level: string }) {
  const currentBadge = stockBadge(level);
  return <span className={`whitespace-nowrap rounded-md border px-2 py-0.5 text-[11px] font-semibold ${currentBadge.c}`}>{currentBadge.t}</span>;
}
const fmtDate = (s: string) => new Date(s).toLocaleDateString("en-GB", { day: "numeric", month: "short", year: "numeric" }).replace(/ (\w{3}) /, (_, m) => ` ${m === "Sep" ? "Sept" : m}, `);
const heads = ["ID", "Product", "Category", "Price", "Quantity", "Stock level", "Inventory state", "Warehouse", "Seller", "Last Updated", "Status", "Action"];

type Props = { rows: StockRow[]; selected: Set<number>; onToggle: (i: number) => void; onToggleAll: () => void };
export default function StockTable({ rows, selected, onToggle, onToggleAll }: Props) {
  const nav = useNavigate();
  const all = rows.length > 0 && selected.size === rows.length;
  return (
    <div className="overflow-x-auto">
      <table className="w-full min-w-[1100px] text-left text-[13px]">
        <thead><tr className="bg-slate-100 text-slate-700">
          <th className="w-12 rounded-l px-4 py-3"><input type="checkbox" checked={all} onChange={onToggleAll} aria-label="Select all" className="h-4 w-4 accent-brand" /></th>
          {heads.map((h, i) => <th key={i} className={`px-3 py-3 font-semibold ${i === heads.length - 1 ? "rounded-r text-center" : ""}`}>{h}</th>)}
        </tr></thead>
        <tbody>
          {rows.map((r, i) => (
            <tr key={i} className="border-b border-slate-100">
              <td className="px-4 py-3.5"><input type="checkbox" checked={selected.has(i)} onChange={() => onToggle(i)} aria-label={`Select ${r.name}`} className="h-4 w-4 accent-brand" /></td>
              <td className="px-3">{r.id}</td>
              <td className="px-3"><span className="flex items-center gap-2">
                <span className="grid h-6 w-6 place-items-center overflow-hidden rounded bg-slate-100 text-slate-400">
                  {r.image ? <img src={r.image} alt="" className="h-full w-full object-cover" /> : <ImageIcon size={14} />}</span>{r.name}</span></td>
              <td className="px-3">{r.category}</td>
              <td className="px-3">${r.price}</td>
              <td className="px-3">{r.quantity === null ? "Unavailable" : `${r.quantity} pcs`}</td>
              <td className="px-3"><StockLevelBadge level={r.stock_level} /></td>
              <td className="px-3">{inventoryStateLabel(r.inventory_status)}</td>
              <td className="px-3">{r.warehouse}</td>
              <td className="px-3">{r.seller}</td>
              <td className="whitespace-nowrap px-3">{fmtDate(r.updated_at)}</td>
              <td className="px-3"><span className={`rounded-md px-2 py-0.5 text-[11px] font-semibold ${r.status === "Draft" ? "bg-slate-200 text-slate-700" : "bg-brand-soft text-brand-dark"}`}>{r.status}</span></td>
              <td className="px-3"><span className="flex items-center justify-center gap-2">
                <button className="btn-primary !py-1.5" onClick={() => nav(`/purchase-orders/new?product=${encodeURIComponent(r.id.replace("#", ""))}`)}>Order Now</button>
                <button className="btn-outline !py-1.5" onClick={() => nav(`/products/${encodeURIComponent(r.id.replace("#", ""))}`)}>View</button></span></td>
            </tr>))}
        </tbody>
      </table>
      {rows.length === 0 && <p className="py-16 text-center text-slate-500">No stock products match these filters. Clear a filter to see more.</p>}
    </div>);
}
