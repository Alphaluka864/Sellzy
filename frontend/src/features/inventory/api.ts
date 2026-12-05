import { api } from "@/lib/api";
import type { ListParams, ListResult } from "@/components/DataListPage";

export type InventoryStatus = "verified" | "missing" | "quarantined" | "unreconciled";
export type InventoryRow = {
  id: number;
  product: string;
  sku: string;
  warehouse: string;
  on_hand: number | null;
  reserved: number | null;
  available: number | null;
  reorder_level: number | null;
  inventory_status: InventoryStatus;
};
export type WarehouseOption = { id: number; name: string };
export type StockAdjustmentRequest = {
  warehouse_id: number;
  quantity_delta: number;
  reason: string;
};

export async function getInventory(p: ListParams): Promise<ListResult<InventoryRow>> {
  return (await api.get("/inventory", { params: Object.fromEntries(Object.entries(p).filter(([, v]) => v !== "")) })).data;
}
export async function getWarehouses(): Promise<WarehouseOption[]> {
  return (await api.get<WarehouseOption[]>("/warehouses")).data;
}
export async function adjust(
  id: number,
  request: StockAdjustmentRequest,
  idempotencyKey: string,
) {
  return (
    await api.post(`/inventory/${id}/adjustments`, request, {
      headers: { "Idempotency-Key": idempotencyKey },
    })
  ).data;
}
