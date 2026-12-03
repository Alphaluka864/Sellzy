import { useMutation, useQueryClient } from "@tanstack/react-query";
import { useNavigate } from "react-router-dom";
import DataListPage, { fmtDate, Tag } from "@/components/DataListPage";
import { cancelWithdraw, getWithdraws, METHODS, type Withdraw, type WStatus } from "./withdrawApi";

const tone: Record<WStatus, string> = { Pending: "bg-amber-100 text-amber-800", Approved: "bg-sky-100 text-sky-800", Paid: "bg-brand-soft text-brand-dark", Rejected: "bg-red-100 text-red-700", Cancelled: "bg-slate-200 text-slate-700" };

function Cancel({ w }: { w: Withdraw }) {
  const qc = useQueryClient();
  const m = useMutation({ mutationFn: () => cancelWithdraw(w.id), onSuccess: () => { qc.invalidateQueries({ queryKey: ["withdraws"] }); qc.invalidateQueries({ queryKey: ["earning-summary"] }); } });
  if (w.status !== "Pending") return <span className="text-slate-400">—</span>;
  return <button className="btn-outline !py-1.5" disabled={m.isPending} onClick={() => confirm(`Cancel withdrawal ${w.id}? The amount returns to your available balance.`) && m.mutate()}>{m.isError ? "Failed, retry" : "Cancel"}</button>;
}
export default function WithdrawsPage() {
  const nav = useNavigate();
  return <DataListPage<Withdraw> title="Withdraws" queryKey="withdraws" fetcher={getWithdraws}
    actions={<button className="btn-primary" onClick={() => nav("/finance/withdraws/new")}>Request Withdrawal</button>}
    filters={[{ key: "status", label: "Status", options: Object.keys(tone) }, { key: "method", label: "Method", options: METHODS }]}
    columns={[
      { header: "Withdrawal ID", cell: (w) => w.id }, { header: "Amount", cell: (w) => `$${w.amount.toLocaleString("en-US")}` }, { header: "Method", cell: (w) => w.method },
      { header: "Account", cell: (w) => w.account }, { header: "Requested", cell: (w) => fmtDate(w.created_at) },
      { header: "Status", cell: (w) => <Tag text={w.status} cls={tone[w.status]} /> }, { header: "Action", cell: (w) => <Cancel w={w} /> },
    ]} />;
}
