import { Box, PackageCheck, PackageMinus, PackageX } from "lucide-react";
import type { Summary } from "./api";

export default function SummaryCards({ data }: { data?: Summary }) {
  const cards = [
    { label: "Total Products", v: data?.total, bg: "bg-card-blue", Icon: Box },
    { label: "In Stock Products", v: data?.in_stock, bg: "bg-card-yellow", Icon: PackageCheck },
    { label: "Low Stock Products", v: data?.low_stock, bg: "bg-card-green", Icon: PackageMinus },
    { label: "Out of Stock", v: data?.out_of_stock, bg: "bg-card-pink", Icon: PackageX },
  ];
  return (
    <>
      <div className="grid grid-cols-1 gap-4 sm:grid-cols-2 xl:grid-cols-4">
        {cards.map(({ label, v, bg, Icon }) => (
          <div key={label} className={`flex items-center gap-4 rounded-xl p-4 ${bg}`}>
            <span className="grid h-[50px] w-[50px] place-items-center rounded-full bg-white"><Icon size={26} strokeWidth={1.5} /></span>
            <div><p className="text-xs font-semibold text-slate-800">{label}</p>
              <p className="text-[26px] font-bold leading-tight text-slate-900">{v ?? "—"}</p></div>
          </div>))}
      </div>
      <dl aria-label="Inventory projection status" className="mt-4 flex flex-wrap gap-x-5 gap-y-2 text-xs text-slate-600">
        {[
          ["Verified", data?.verified],
          ["Missing", data?.missing],
          ["Quarantined", data?.quarantined],
          ["Unreconciled", data?.unreconciled],
        ].map(([label, count]) => (
          <div key={label} className="flex gap-1">
            <dt>{label}:</dt><dd className="font-semibold">{count ?? "—"}</dd>
          </div>
        ))}
      </dl>
    </>
  );
}
