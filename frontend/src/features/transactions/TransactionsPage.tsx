import DataListPage, { fmtDate, Tag, type ListParams, type ListResult } from "@/components/DataListPage";
import { api } from "@/lib/api";

type Txn = { id: string; order: string; customer: string; method: string; amount: number; status: "Completed" | "Pending" | "Failed"; created_at: string };
const tone = { Completed: "bg-brand-soft text-brand-dark", Pending: "bg-amber-100 text-amber-800", Failed: "bg-red-100 text-red-700" };

async function fetchTxns(p: ListParams): Promise<ListResult<Txn>> {
  return (await api.get("/transactions", { params: Object.fromEntries(Object.entries(p).filter(([, v]) => v !== "")) })).data;
}

export default function TransactionsPage() {
  return <DataListPage<Txn> title="Transactions" queryKey="transactions" fetcher={fetchTxns}
    filters={[{ key: "status", label: "Status", options: ["Completed", "Pending", "Failed"] }, { key: "method", label: "Method", options: ["Card", "Mobile Money", "Bank Transfer"] }]}
    columns={[
      { header: "Transaction ID", cell: (t) => t.id }, { header: "Order", cell: (t) => t.order }, { header: "Customer", cell: (t) => t.customer },
      { header: "Method", cell: (t) => t.method }, { header: "Amount", cell: (t) => `$${t.amount}` }, { header: "Date", cell: (t) => fmtDate(t.created_at) },
      { header: "Status", cell: (t) => <Tag text={t.status} cls={tone[t.status]} /> },
    ]} />;
}
