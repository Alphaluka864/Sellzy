import { useQuery } from "@tanstack/react-query";
import { Clock, Landmark, PiggyBank, Wallet } from "lucide-react";
import DataListPage, { fmtDate, Tag } from "@/components/DataListPage";
import { getEarningSummary, getEarnings, type Earning } from "./earningApi";

const money = (n: number) => `$${n.toLocaleString("en-US")}`;

export default function EarningPage() {
  const s = useQuery({ queryKey: ["earning-summary"], queryFn: getEarningSummary });
  const cards = [
    { l: "Total Earnings", v: s.data?.total, bg: "bg-card-blue", I: Wallet }, { l: "Available Balance", v: s.data?.available, bg: "bg-card-green", I: PiggyBank },
    { l: "Pending Clearance", v: s.data?.pending, bg: "bg-card-yellow", I: Clock }, { l: "Withdrawn", v: s.data?.withdrawn, bg: "bg-card-pink", I: Landmark },
  ];
  return (
    <div className="space-y-4">
      <section className="rounded-2xl bg-white p-5 shadow-sm">
        <h1 className="mb-5 text-lg font-bold text-slate-900">Earning</h1>
        {s.isError && <p role="alert" className="mb-3 rounded-lg bg-red-50 p-3 text-sm text-red-700">Could not load your balances. Check that the API is running and that you are signed in.</p>}
        <div className="grid grid-cols-1 gap-4 sm:grid-cols-2 xl:grid-cols-4">
          {cards.map(({ l, v, bg, I }) => <div key={l} className={`flex items-center gap-4 rounded-xl p-4 ${bg}`}>
            <span className="grid h-[50px] w-[50px] place-items-center rounded-full bg-white"><I size={24} strokeWidth={1.5} /></span>
            <div><p className="text-xs font-semibold text-slate-800">{l}</p><p className="text-[26px] font-bold leading-tight text-slate-900">{v === undefined ? "—" : money(v)}</p></div></div>)}
        </div>
      </section>
      <DataListPage<Earning> title="Earning History" queryKey="earnings" fetcher={getEarnings}
        filters={[{ key: "status", label: "Status", options: ["Available", "Pending"] }]}
        columns={[
          { header: "Earning ID", cell: (e) => e.id }, { header: "Order", cell: (e) => e.order }, { header: "Gross", cell: (e) => money(e.gross) },
          { header: "Fee", cell: (e) => money(e.fee) }, { header: "Net", cell: (e) => money(e.net) }, { header: "Date", cell: (e) => fmtDate(e.created_at) },
          { header: "Status", cell: (e) => <Tag text={e.status} cls={e.status === "Available" ? "bg-brand-soft text-brand-dark" : "bg-amber-100 text-amber-800"} /> },
        ]} />
    </div>);
}
