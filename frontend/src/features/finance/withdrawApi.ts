import { api } from "@/lib/api";
import type { ListParams, ListResult } from "@/components/DataListPage";

export const METHODS = ["Bank Transfer", "Mobile Money"];
export type WStatus = "Pending" | "Approved" | "Paid" | "Rejected" | "Cancelled";
export type Withdraw = { id: string; amount: number; method: string; account: string; status: WStatus; created_at: string };
export type NewWithdraw = { amount: number; method: string; account: string };
export async function getWithdraws(p: ListParams): Promise<ListResult<Withdraw>> {
  return (await api.get("/finance/withdraws", { params: Object.fromEntries(Object.entries(p).filter(([, v]) => v !== "")) })).data;
}
export async function requestWithdraw(w: NewWithdraw) {
  await api.post("/finance/withdraws", w);
}
export async function cancelWithdraw(id: string) {
  await api.patch(`/finance/withdraws/${id}`, { status: "Cancelled" });
}
