import { useMutation, useQueryClient } from "@tanstack/react-query";
import DataListPage, { fmtDate, Tag } from "@/components/DataListPage";
import { decideRefund, getRefunds, type Refund, type RStatus } from "./refundApi";

const tone: Record<RStatus, string> = { Pending: "bg-amber-100 text-amber-800", Approved: "bg-brand-soft text-brand-dark", Rejected: "bg-red-100 text-red-700" };

function Decide({ r }: { r: Refund }) {
  const qc = useQueryClient();
  const m = useMutation({ mutationFn: (s: "Approved" | "Rejected") => decideRefund(r.id, s),
    onSuccess: () => { ["refunds", "transactions", "earning-summary"].forEach((k) => qc.invalidateQueries({ queryKey: [k] })); } });
  if (r.status !== "Pending") return <span className="text-slate-400">—</span>;
  const go = (s: "Approved" | "Rejected") => confirm(s === "Approved" ? `Approve a $${r.amount} refund for order ${r.order}? This pays the customer back.` : `Reject the refund request for order ${r.order}?`) && m.mutate(s);
  return (
    <span className="flex items-center gap-2">
      <button className="btn-primary !py-1.5" disabled={m.isPending} onClick={() => go("Approved")}>Approve</button>
      <button className="btn-outline !py-1.5" disabled={m.isPending} onClick={() => go("Rejected")}>Reject</button>
      {m.isError && <span role="alert" className="text-xs text-red-700">Failed</span>}
    </span>);
}
export default function RefundsPage() {
  return <DataListPage<Refund> title="Refunds" queryKey="refunds" fetcher={getRefunds}
    filters={[{ key: "status", label: "Status", options: Object.keys(tone) }]}
    columns={[
      { header: "Refund ID", cell: (r) => r.id }, { header: "Order", cell: (r) => r.order }, { header: "Customer", cell: (r) => r.customer },
      { header: "Amount", cell: (r) => `$${r.amount}` }, { header: "Reason", cell: (r) => r.reason }, { header: "Requested", cell: (r) => fmtDate(r.created_at) },
      { header: "Status", cell: (r) => <Tag text={r.status} cls={tone[r.status]} /> }, { header: "Action", cell: (r) => <Decide r={r} /> },
    ]} />;
}
