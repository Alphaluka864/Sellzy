import { useMutation, useQueryClient } from "@tanstack/react-query";
import { useNavigate } from "react-router-dom";
import DataListPage, { fmtDate, Tag } from "@/components/DataListPage";
import { deleteCoupon, getCoupons, setCouponActive, type Coupon } from "./api";

function Actions({ c }: { c: Coupon }) {
  const qc = useQueryClient();
  const done = () => qc.invalidateQueries({ queryKey: ["coupons"] });
  const toggle = useMutation({ mutationFn: () => setCouponActive(c.id, !c.active), onSuccess: done });
  const del = useMutation({ mutationFn: () => deleteCoupon(c.id), onSuccess: done });
  const busy = toggle.isPending || del.isPending;
  return (
    <span className="flex items-center gap-2">
      <button className="btn-outline !py-1.5" disabled={busy} onClick={() => toggle.mutate()}>{c.active ? "Deactivate" : "Activate"}</button>
      <button className="btn-outline !py-1.5 !text-red-700" disabled={busy} onClick={() => confirm(`Delete coupon ${c.code}? This cannot be undone.`) && del.mutate()}>Delete</button>
      {(toggle.isError || del.isError) && <span role="alert" className="text-xs text-red-700">Failed</span>}
    </span>);
}
export default function CouponsPage() {
  const nav = useNavigate();
  return <DataListPage<Coupon> title="Coupon" queryKey="coupons" dateFilter={false} fetcher={getCoupons}
    actions={<button className="btn-primary" onClick={() => nav("/coupons/new")}>Create Coupon</button>}
    filters={[{ key: "status", label: "Status", options: ["Active", "Inactive"] }]}
    columns={[
      { header: "Code", cell: (c) => <span className="font-semibold">{c.code}</span> }, { header: "Discount", cell: (c) => (c.type === "Percentage" ? `${c.value}%` : `$${c.value}`) },
      { header: "Min. order", cell: (c) => `$${c.min_order}` }, { header: "Used", cell: (c) => `${c.used} / ${c.usage_limit ?? "∞"}` },
      { header: "Expires", cell: (c) => (c.expires_at ? fmtDate(c.expires_at) : "Never") },
      { header: "Status", cell: (c) => <Tag text={c.active ? "Active" : "Inactive"} cls={c.active ? "bg-brand-soft text-brand-dark" : "bg-slate-200 text-slate-700"} /> },
      { header: "Action", cell: (c) => <Actions c={c} /> },
    ]} />;
}
