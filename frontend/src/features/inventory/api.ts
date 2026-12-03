import { api } from "@/lib/api";
import type { ListParams, ListResult } from "@/components/DataListPage";

export type InventoryRow = { id: number; product: string; sku: string; warehouse: string; on_hand: number; reserved: number; reorder_level: number };
export async function getInventory(p: ListParams): Promise<ListResult<InventoryRow>> {
  return (await api.get("/inventory", { params: Object.fromEntries(Object.entries(p).filter(([, v]) => v !== "")) })).data;
}
export async function getWarehouses(): Promise<string[]> {
  const { data } = await api.get("/warehouses");
  return (data.items ?? data).map((w: any) => (typeof w === "string" ? w : w.name ?? w.code));
}
export async function adjust(id: number, on_hand: number) {
  await api.patch(`/inventory/${id}`, { on_hand });
}
