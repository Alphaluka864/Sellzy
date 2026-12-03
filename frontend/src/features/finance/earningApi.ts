import { api } from "@/lib/api";
import type { ListParams, ListResult } from "@/components/DataListPage";

export type EarningSummary = { total: number; available: number; pending: number; withdrawn: number };
export type Earning = { id: string; order: string; gross: number; fee: number; net: number; status: "Available" | "Pending"; created_at: string };
export async function getEarningSummary(): Promise<EarningSummary> {
  return (await api.get("/finance/earnings/summary")).data;
}
export async function getEarnings(p: ListParams): Promise<ListResult<Earning>> {
  return (await api.get("/finance/earnings", { params: Object.fromEntries(Object.entries(p).filter(([, v]) => v !== "")) })).data;
}
