import { api } from "@/lib/api";
import type { ListParams, ListResult } from "@/components/DataListPage";

export type RStatus = "Pending" | "Approved" | "Rejected";
export type Refund = { id: string; order: string; customer: string; amount: number; reason: string; status: RStatus; created_at: string };
export async function getRefunds(p: ListParams): Promise<ListResult<Refund>> {
  return (await api.get("/finance/refunds", { params: Object.fromEntries(Object.entries(p).filter(([, v]) => v !== "")) })).data;
}
export async function decideRefund(id: string, status: Exclude<RStatus, "Pending">) {
  await api.patch(`/finance/refunds/${id}`, { status });
}
